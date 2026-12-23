#!/bin/bash
set +x
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp match_demo.py fixtures/invoice.mock.json fixtures/receipt.mock.json fixtures/order.mock.json validate-order.py verify-access.sh .env.example "$tmp/"
cd "$tmp"
umask 077
# No live configuration copied. The fake curl checks stdin and arguments.
export PATH="$tmp:$PATH"
cat > curl <<'MOCK'
#!/bin/bash
set -eu
echo call >> calls
[[ $1 == -q && "$*" != *"$marker"* && "$*" != *"test_key"* && "$*" != *"--location"* ]] || exit 91
IFS= read -r auth
probe=$marker
[[ $scenario != invalid ]] || probe=invalid_erp01_probe
[[ $auth == "Authorization: token test_key:$probe" ]] || exit 92
url=${!#}
case "$url" in
  http://localhost:8080/api/method/frappe.auth.get_logged_user)
    case $scenario in
      invalid) echo '{"exc_type":"AuthenticationError"}'; echo 401 ;;
      guest) echo '{"message":"Guest"}'; echo 200 ;;
      wrong) echo '{"message":"other@example.invalid"}'; echo 200 ;;
      timeout) exit 28 ;;
      network) exit 7 ;;
      redirect) echo '{}'; echo 302 ;;
      malformed) echo broken; echo 200 ;;
      shape) echo '{"message":3}'; echo 200 ;;
      unknown) echo '{}'; echo 403 ;;
      *) echo '{"message":"procureiq-reader@example.invalid"}'; echo 200 ;;
    esac ;;
  http://localhost:8080/api/resource/Purchase%20Order/PO-TEST-001)
    case $scenario in
      receipt-*|match-*) cat order-response; echo 200 ;;
      po-denied) echo '{"exc_type":"PermissionError"}'; echo 403 ;;
      po-missing) echo '{"exc_type":"DoesNotExistError"}'; echo 404 ;;
      *) cat response; echo 200 ;;
    esac ;;
  http://localhost:8080/api/resource/Purchase%20Invoice\?filters=*TEST%201*docstatus*\&limit_page_length=1)
    case $scenario in
      invoices-denied) echo '{"exc_type":"PermissionError"}'; echo 403 ;;
      invoices-empty) echo '{"data":[]}'; echo 200 ;;
      invoices-found) printf '{"data":[{"name":"%s"}]}\n' "$marker"; echo 200 ;;
      *) echo '{"data":{}}'; echo 200 ;;
    esac ;;
  http://localhost:8080/api/resource/Purchase%20Receipt/PR-TEST-002)
    cat second-response; echo 200 ;;
  http://localhost:8080/api/resource/Purchase%20Receipt/PR-TEST-001)
    if [[ $scenario == match-* ]]; then cat receipt-response; echo 200
    elif [[ $scenario == receipt-denied ]]; then echo '{"exc_type":"PermissionError"}'; echo 403
    else cat response; echo 200; fi ;;
  http://localhost:8080/api/resource/Purchase%20Invoice/PI-SIM-001)
    if [[ $scenario == match-denied ]]; then echo '{"exc_type":"PermissionError"}'; echo 403
    else cat response; echo 200; fi ;;
  http://localhost:8080/api/resource/Supplier/TEST%201)
    case $scenario in
      badsupplier) echo '{"data":{}}' ;;
      wrongname) echo '{"data":{"name":"TEST 1","supplier_name":"Other Supplier","doctype":"Supplier","disabled":0}}' ;;
      *) printf '{"data":{"name":"TEST 1","supplier_name":"Tech Source Solution Pvt Ltd","doctype":"Supplier","disabled":0,"private":"%s"}}\n' "$marker" ;;
    esac
    echo 200 ;;
  http://localhost:8080/api/resource/Company/Apex%20Manufacturing%20Pvt%20Ltd)
    if [[ $scenario == denied ]]; then echo '{"exc_type":"PermissionError"}'; echo 403
    else echo '{}'; echo 200; fi ;;
  http://localhost:8080/api/resource/Supplier/PROCUREIQ-NONEXISTENT-ERP01)
    echo '{"exc_type":"DoesNotExistError"}'; echo 404 ;;
  *) exit 93 ;;
esac
MOCK
chmod +x curl
export marker="canary_${RANDOM}_${RANDOM}"
check() {
  export scenario=$1
  : > calls
  rc=0
  bash -x ./verify-access.sh "${4:-read}" "${@:5}" >result 2>diagnostic || rc=$?
  cat result diagnostic >output
  if [[ $rc != "$2" || $(wc -l <calls | tr -d ' ') != "$3" || $(<output) == *"$marker"* || $(<output) == *test_key* ]]; then
    echo "FAIL $1 (exit $rc)"; exit 1
  fi
  echo "PASS $1"
}
check absent 2 0
cp .env.example .env
chmod 600 .env
check empty 2 0
sed -e "s/API_SECRET=$/API_SECRET=$marker/" -e 's/API_KEY=$/API_KEY=test_key/' -e 's/ID=$/ID=TEST 1/' .env.example > good
sed 's/localhost/localhost.attacker.invalid/' good > .env
check destination 2 0
cp good .env
echo '$(touch executed)' >> .env
check literal 2 0
[[ ! -e executed ]]
cp good .env
chmod 644 .env
check permissions 2 0
chmod 600 .env
check success 0 2
check invalid 3 1 invalid
check guest 3 1
check wrong 3 1
check denied 4 2 denied
check overprivileged 10 2 denied
check missing 5 2 missing
check network 6 1
check timeout 7 1
check malformed 8 1
check shape 8 1
check badsupplier 8 2
check wrongname 8 2
check redirect 9 1
check unknown 9 1

check po-no-id 2 0 po
check po-path 2 0 po ../other
check po-denied 4 2 po PO-TEST-001
check po-missing 5 2 po PO-TEST-001
jq --arg hidden "$marker" '.data.owner=$hidden | .data.items[0].private=$hidden' order.mock.json >response
check po-success 0 2 po PO-TEST-001
jq -e --slurpfile expected order.mock.json '. == $expected[0]' result >/dev/null

reject_order() {
  jq "$2" order.mock.json >response
  check "$1" 8 2 po PO-TEST-001
  [[ ! -s result ]]
}
reject_order po-draft '.data.docstatus=0'
reject_order po-cancelled '.data.docstatus=2'
reject_order po-boolean '.data.docstatus=true'
reject_order po-company '.data.company="Other"'
reject_order po-supplier '.data.supplier="Other"'
reject_order po-id '.data.name="Other"'
reject_order po-currency '.data.currency="USD"'
reject_order po-total '.data.grand_total=1'
reject_order po-tax '.data.total_taxes_and_charges=1'
reject_order po-empty '.data.items=[]'
reject_order po-extra '.data.items += .data.items'
reject_order po-item '.data.items[0].item_code="Other"'
reject_order po-parent '.data.items[0].parent="Other"'
reject_order po-line-id 'del(.data.items[0].name)'
reject_order po-qty '.data.items[0].qty=90'
reject_order po-rate '.data.items[0].rate="50000"'
reject_order po-amount '.data.items[0].amount=1'
sed 's/50000\.00,/50000.00000000000000001,/' order.mock.json >response
check po-precision 8 2 po PO-TEST-001

receipt_args=(receipt PR-TEST-001 PO-TEST-001)
check receipt-path 2 0 receipt ../bad PO-TEST-001
jq '.data |= (.per_received=80 | .per_billed=0 | .items[0].received_qty=80)' order.mock.json >order-response
check receipt-denied 4 3 "${receipt_args[@]}"
jq --arg hidden "$marker" '.data.owner=$hidden | .data.items[0].private=$hidden' receipt.mock.json >response
check receipt-success 0 3 "${receipt_args[@]}"
jq -e --slurpfile expected receipt.mock.json '. == $expected[0]' result >/dev/null
reject_receipt() {
  jq "$2" receipt.mock.json >response
  check "receipt-$1" 8 3 "${receipt_args[@]}"
  [[ ! -s result ]]
}
reject_receipt draft '.data.docstatus=0'
reject_receipt return '.data.is_return=1'
reject_receipt supplier '.data.supplier="Other"'
reject_receipt order '.data.items[0].purchase_order="Other"'
reject_receipt line '.data.items[0].purchase_order_item="Other"'
reject_receipt rejected '.data.items[0].rejected_qty=20'
reject_receipt quantity '.data.items[0].qty=100'
reject_receipt total '.data.grand_total=5000000'
reject_receipt extra '.data.items += .data.items'
reject_receipt warehouse '.data.items[0].warehouse="Other"'
jq ".data.per_received=100" order-response >changed && mv changed order-response
reject_receipt progress '.'

check invoices-denied 4 2 invoices
check invoices-empty 0 2 invoices
grep -q '^No submitted supplier invoices visible$' result
check invoices-found 0 2 invoices
grep -q '^Submitted supplier invoice visible$' result
check invoices-invalid 8 2 invoices

match_args=(match PR-TEST-001 PO-TEST-001 PI-SIM-001)
check match-path 2 0 match PR-TEST-001 PO-TEST-001 ../bad
jq '.data |= (.per_received=80 | .per_billed=100 | .items[0].received_qty=80)' order.mock.json >order-response
jq '.data.status="Completed"' receipt.mock.json >receipt-response
jq --arg hidden "$marker" '.data |= (.supplier="TEST 1" | .docstatus=1 |
  .status="Unpaid" | .is_paid=0 | .update_stock=0 | .outstanding_amount=5000000 |
  .items[0].purchase_order="PO-TEST-001" | .items[0].po_detail="line-test-1" |
  .owner=$hidden)' invoice.mock.json >bill
cp bill response
check match-denied 4 4 "${match_args[@]}"
check match-success 0 4 "${match_args[@]}"
jq -e '.ordered==100 and .accepted==80 and .invoiced==100 and .excess_qty==20
  and .difference_inr==1000000 and .review_required==true' result >/dev/null
reject_match() {
  jq "$2" bill >response
  check "match-$1" 8 4 "${match_args[@]}"
  [[ ! -s result ]]
}
reject_match draft '.data.docstatus=0'
reject_match paid '.data.is_paid=1'
reject_match stock '.data.update_stock=1'
reject_match amount '.data.outstanding_amount=0'
reject_match line '.data.items[0].po_detail="other"'
reject_match receipt '.data.items[0].pr_detail="other"'
reject_match extra '.data.items += .data.items'
reject_match quantity '.data.items[0].qty=80'
jq '.data.modified="2026-12-23 22:57:19.123456"' bill >response
check match-duplicate 2 0 "${match_args[@]}" PR-TEST-001
jq '.data |= (.name="PR-TEST-002" | .total_qty=20 | .grand_total=1000000 |
  .net_total=1000000 | .items[0] |= (.name="second-row" | .parent="PR-TEST-002" |
  .qty=20 | .received_qty=20 | .amount=1000000 | .net_amount=1000000))' receipt-response >second-response
check match-stale 8 5 "${match_args[@]}" PR-TEST-002
jq '.data |= (.per_received=100 | .per_billed=100 | .items[0].received_qty=100)' order.mock.json >order-response
check match-complete 0 5 "${match_args[@]}" PR-TEST-002
jq -e '.accepted==100 and .difference_inr==0 and .review_required==false' result >/dev/null
jq -e '.total_inr==5000000 and .invoice_modified=="2026-12-23 22:57:19.123456"' result >/dev/null
cp bill response
check match-missing-revision 8 5 "${match_args[@]}" PR-TEST-002
