# E-ink display client

Raspberry Pi client for the Pimoroni Inky Impression E673 / Spectra 6 7.3-inch
display.

Requires 2.4 GHz only

## Set up a Pi

```bash
sudo apt update && sudo apt install -y git
cd ~
git clone https://github.com/marcusottosen/e-ink-display-client.git
cd ~/e-ink-display-client
sudo ./pi-agent/scripts/install-pi-agent.sh "$PWD"

sudoedit /etc/inky-agent/config.env
# Set the server URL and optional Cloudflare credentials (see below).
sudoedit /boot/firmware/config.txt
# Comment out dtparam=spi=on; retain the SPI overlay and I2C settings.
sudo reboot
```

After reconnecting to the Pi:

```bash
sudo systemctl enable --now inky-agent
systemctl status inky-agent
```

## Edit the agent configuration

```bash
sudoedit /etc/inky-agent/config.env
```

### Connect to a remote host through Cloudflare Access

Create a Cloudflare Access service token and include that token in a
**Service Auth** policy for the application hostname. A separate **Allow**
policy can authenticate family members or other approved users in their browsers.

Edit `/etc/inky-agent/config.env` on the Pi and set:

```dotenv
INKY_AGENT_SERVER_URL=https://inky.example.com
INKY_AGENT_CF_ACCESS_CLIENT_ID=YOUR_CLIENT_ID
INKY_AGENT_CF_ACCESS_CLIENT_SECRET=YOUR_CLIENT_SECRET
```

Replace the example hostname and placeholders with your application URL and
service token credentials. Both credentials are required when Cloudflare Access
is enabled, and the URL must use HTTPS. Leave both fields empty for a local LAN
connection. `INKY_AGENT_DEVICE_TOKEN` is independent; leave it empty unless the
host itself uses bearer-token authentication.

Never add real tokens to the repository. Keep them in the installer-created
`/etc/inky-agent/config.env` file, which is readable by the restricted service
account. If upgrading an existing installation, add the two new fields manually
because the installer preserves your existing configuration.

After editing the configuration:

```bash
sudo systemctl restart inky-agent
sudo journalctl -u inky-agent -f
```

## Add WiFi SSID
`````js
sudo nmcli connection add type wifi \
  ifname wlan0 \
  con-name "a WiFi" \
  ssid "SSID" \
  wifi-sec.key-mgmt wpa-psk \
  wifi-sec.psk "PASSWORD"

sudo nmcli connection modify "a WiFi" \
  connection.autoconnect yes \
  connection.autoconnect-priority 20
`````

## Update an installed Pi

```bash
cd ~/e-ink-display-client
git pull --ff-only
sudo ./pi-agent/scripts/install-pi-agent.sh "$PWD"
sudo systemctl restart inky-agent
```
