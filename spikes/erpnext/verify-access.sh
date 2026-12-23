#!/bin/bash
set +x
set -eu
set -o pipefail
export LC_ALL=C
cd "$(dirname "$0")"
fail() { printf '%s\n' "$2" >&2; exit "$1"; }
config_error() { fail 2 'Invalid or missing private configuration'; }
command -v jq >/dev/null && command -v curl >/dev/null || fail 2 'Require jq and curl'
[[ -f .env && ! -L .env && -O .env ]] || config_error
mode=$(stat -f '%Lp' .env 2>/dev/null || stat -c '%a' .env) || config_error
[[ $mode == 600 ]] || config_error

# Parse literal values only. Never source a file or export credentials.
unset token_key token_secret base expected supplier line value body reply
seen=' '
while IFS= read -r line || [[ -n $line ]]; do
  case $line in ''|'#'*) continue ;; *=*) ;; *) config_error ;; esac
  name=${line%%=*}
  value=${line#*=}
  [[ -n $value && $seen != *" $name "* && $value != *[[:cntrl:]]* ]] || config_error
  case $name in
    ERPNEXT_BASE_URL) base=$value ;;
    ERPNEXT_API_KEY) token_key=$value ;;
    ERPNEXT_API_SECRET) token_secret=$value ;;
    ERPNEXT_EXPECTED_USER) expected=$value ;;
    ERPNEXT_SUPPLIER_ID) supplier=$value ;;
    *) config_error ;;
  esac
  seen="$seen$name "
done < .env
unset line value
[[ ${base:-} == http://localhost:8080 || ${base:-} == http://127.0.0.1:8080 ]] || config_error
[[ ${token_key:-} =~ ^[a-zA-Z0-9_-]+$ && ${token_secret:-} =~ ^[a-zA-Z0-9_-]+$ ]] || config_error
[[ ${expected:-} =~ ^[^[:space:]@]+@[^[:space:]@]+$ && -n ${supplier:-} && $supplier != . && $supplier != .. && $supplier != */* ]] || config_error

# Response stays in memory. Only the check label and HTTP code are printed.
request() {
  local reply rc kind
  reply=$(printf 'Authorization: token %s:%s\n' "$token_key" "$token_secret" |
    curl -q --silent --noproxy '*' --proto '=http' --resolve localhost:8080:127.0.0.1 \
      --connect-timeout 3 --max-time 10 --max-filesize 1048576 --header @- \
      --header 'Accept: application/json' --write-out '\n%{http_code}' "$base/api/$2" 2>/dev/null) || {
        rc=$?
        case $rc in
          28) fail 7 'Request timed out' ;;
          63) fail 8 'Oversized response' ;;
          *) fail 6 'Transport failure' ;;
        esac
      }
  status=${reply##*$'\n'}
  body=${reply%$'\n'*}
  [[ $status =~ ^[1-5][0-9][0-9]$ ]] || fail 8 'Invalid HTTP status'
  printf '%s HTTP %s\n' "$1" "$status"
  [[ $status != 3* ]] || fail 9 'Redirect refused'
  kind=$(printf '%s' "$body" | jq -ser '
    if length == 1 and (.[0]|type == "object") then
      (.[0].exc_type // "none") | strings
    else error("shape") end' 2>/dev/null) || fail 8 'Invalid JSON or response shape'
  if [[ $status == 4* ]]; then
    case $kind in
      AuthenticationError) fail 3 'Authentication rejected' ;;
      PermissionError) fail 4 'Permission denied' ;;
      DoesNotExistError) fail 5 'Record missing' ;;
    esac
  fi
  [[ $status == 2* && $kind == none ]] || fail 9 'Unclassified ERP response'
  printf '%s' "$body" | jq -e 'has("exception") or has("exc") or has("error") or has("exc_type")' >/dev/null && fail 8 'Unexpected error envelope'
  return 0
}
encode() { jq -nr --arg id "$1" '$id|@uri'; }
identity() {
  request identity method/frappe.auth.get_logged_user
  printf '%s' "$body" | jq -e '.message | type == "string" and length > 0' >/dev/null || fail 8 'Invalid identity response'
  printf '%s' "$body" | jq -e --arg user "$expected" '.message == $user' >/dev/null || fail 3 'Unexpected identity'
}

case ${1:-read} in
  invoices)
    [[ $# == 1 ]] || fail 2 'Usage: verify-access.sh invoices'
    identity >&2
    filters=$(jq -cnr --arg supplier "$supplier" '[["supplier","=",$supplier],["docstatus","=",1]]|@uri')
    request invoices "resource/Purchase%20Invoice?filters=$filters&limit_page_length=1" >&2
    printf '%s' "$body" | jq -er '
      .data | select(type == "array" and length <= 1) |
      if length == 0 then "No submitted supplier invoices visible"
      elif (.[0].name | type == "string" and length > 0) then "Submitted supplier invoice visible"
      else empty end' 2>/dev/null || fail 8 'Unexpected invoice list'
    ;;
  receipt|match)
    if [[ $1 == match ]]; then
      if [[ $# == 5 ]]; then
        [[ $5 =~ ^[A-Za-z0-9][A-Za-z0-9_-]{0,139}$ && $5 != "$2" ]] ||
          fail 2 'Supply a distinct second receipt ID'
        second_id=$5
        set -- "$1" "$2" "$3" "$4"
      else
        second_id=''
      fi
      [[ $# == 4 && $4 =~ ^[A-Za-z0-9][A-Za-z0-9_-]{0,139}$ ]] ||
        fail 2 'Supply receipt, order and invoice IDs'
      invoice_id=$4
      set -- "$1" "$2" "$3"
    fi
    [[ $# == 3 && $2 =~ ^[A-Za-z0-9][A-Za-z0-9_-]{0,139}$ && $3 =~ ^[A-Za-z0-9][A-Za-z0-9_-]{0,139}$ ]] ||
      fail 2 'Supply a receipt ID and order ID'
    command -v python3 >/dev/null || fail 2 'Require Python 3 for receipt checks'
    identity >&2
    request order "resource/Purchase%20Order/$(encode "$3")" >&2
    order_body=$body
    request receipt "resource/Purchase%20Receipt/$(encode "$2")" >&2
    if [[ $1 == match ]]; then
      receipt_body=$body
      request invoice "resource/Purchase%20Invoice/$(encode "$invoice_id")" >&2
      documents=("$order_body" "$receipt_body" "$body")
      args=("$3" "$supplier" "$2" "$invoice_id")
      if [[ -n $second_id ]]; then
        request second "resource/Purchase%20Receipt/$(encode "$second_id")" >&2
        documents+=("$body")
        args+=("$second_id")
      fi
      { printf '%s' "${documents[0]}"; printf '\0%s' "${documents[@]:1}"; } |
        python3 -I validate-order.py "${args[@]}" ||
        fail 8 'Three-way validation failed'
      exit 0
    fi
    printf '%s\0%s' "$order_body" "$body" | python3 -I validate-order.py "$3" "$supplier" "$2" ||
      fail 8 'Receipt validation failed'
    ;;
  po)
    [[ $# == 2 && $2 =~ ^[A-Za-z0-9][A-Za-z0-9_-]{0,139}$ ]] ||
      fail 2 'Supply one purchase order ID using letters, digits, dash or underscore'
    command -v python3 >/dev/null || fail 2 'Require Python 3 for order checks'
    identity >&2
    request order "resource/Purchase%20Order/$(encode "$2")" >&2
    printf '%s' "$body" | python3 -I validate-order.py "$2" "$supplier" ||
      fail 8 'Order validation failed'
    ;;
  read)
    identity
    request supplier "resource/Supplier/$(encode "$supplier")"
    printf '%s' "$body" | jq -e --arg id "$supplier" '
      .data | .doctype == "Supplier" and .name == $id and
      .supplier_name == "Tech Source Solution Pvt Ltd" and .disabled == 0' >/dev/null 2>/dev/null ||
      fail 8 'Unexpected or disabled supplier'
    echo 'Authorized supplier verified' ;;
  invalid)
    token_secret="invalid_erp01_probe"
    identity
    fail 10 'Invalid credential unexpectedly accepted' ;;
  denied)
    identity
    request restricted "resource/Company/$(encode 'Apex Manufacturing Pvt Ltd')"
    fail 10 'Restricted request succeeded' ;;
  missing)
    identity
    request missing resource/Supplier/PROCUREIQ-NONEXISTENT-ERP01
    fail 10 'Missing-record request succeeded' ;;
  *) fail 2 'Usage: verify-access.sh [read|invoices|invalid|denied|missing|po ORDER_ID|receipt RECEIPT_ID ORDER_ID|match RECEIPT_ID ORDER_ID INVOICE_ID [SECOND_RECEIPT_ID]]' ;;
esac
