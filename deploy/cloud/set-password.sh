#!/bin/bash
# NETREPLAY: change the site's username and password.
# Run from the project folder:  bash deploy/cloud/set-password.sh
set -euo pipefail

read -r -p "Username: " SITE_USER
while true; do
  read -r -s -p "Password: " P1; echo
  read -r -s -p "Password again: " P2; echo
  [ -n "$P1" ] && [ "$P1" = "$P2" ] && break
  echo "The passwords were empty or did not match; try again."
done
printf '%s:%s\n' "$SITE_USER" "$(openssl passwd -apr1 "$P1")" | sudo tee /etc/nginx/netreplay.htpasswd >/dev/null
sudo chown root:www-data /etc/nginx/netreplay.htpasswd
sudo chmod 640 /etc/nginx/netreplay.htpasswd
sudo systemctl reload nginx
echo "Password changed."
