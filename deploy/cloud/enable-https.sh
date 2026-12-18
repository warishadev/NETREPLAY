#!/bin/bash
# NETREPLAY: switch the cloud server to HTTPS with a free certificate.
# Needs port 443 open in the cloud console. Run from the project folder:
#     bash deploy/cloud/enable-https.sh                     # free 1-2-3-4.sslip.io address
#     bash deploy/cloud/enable-https.sh netreplay.duckdns.org   # your own domain or subdomain
# A domain of your own must already point to this server's IP.
set -euo pipefail

IP="$(curl -fs https://api.ipify.org)"
DOMAIN="${1:-${IP//./-}.sslip.io}"
SITE=/etc/nginx/sites-available/netreplay

read -r -p "Email for certificate expiry notices: " EMAIL
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y certbot python3-certbot-nginx
NAMES="$DOMAIN"; ARGS=(-d "$DOMAIN")
if [ -z "${1:-}" ] || [[ "$DOMAIN" == *.sslip.io || "$DOMAIN" == *.duckdns.org ]]; then :;
elif getent hosts "www.$DOMAIN" >/dev/null; then NAMES="$DOMAIN www.$DOMAIN"; ARGS+=(-d "www.$DOMAIN"); fi
sudo sed -i "s/server_name .*;/server_name $NAMES;/" "$SITE"
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx "${ARGS[@]}" --redirect --agree-tos --non-interactive -m "$EMAIL"
echo "Done. Open https://$DOMAIN"
