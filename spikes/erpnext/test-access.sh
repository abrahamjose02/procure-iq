#!/bin/bash
set +x
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp verify-access.sh .env.example "$tmp/"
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
  bash -x ./verify-access.sh "${4:-read}" >output 2>&1 || rc=$?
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
