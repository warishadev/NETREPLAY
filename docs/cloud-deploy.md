# NETREPLAY: full version on a free cloud server

This puts the whole app online, exactly as it runs on the VM: real Mininet runs, the
editors, results, replay and Compare, at **https://netreplay.me**. It's public: anyone can
use every feature without signing in.

- **Demos are shared and read-only:** the demo topologies, their scenarios and the recorded
  runs are visible to everyone and can't be edited or deleted.
- **Your own work is private to your browser:** topologies, scenarios and runs a visitor
  creates are saved under a random id kept in that browser, so only that browser sees,
  edits or deletes them. Clearing the browser's site data loses access to them.
- **Limits:** one Mininet run at a time for the whole site, and at most 3 run starts a
  minute per visitor.

How it works: nginx marks every request as public, and the backend applies the rules in
`backend/app/core/access.py`. Scripts run on the server itself bypass nginx, so anything
they create (for example `load_examples`) becomes a demo.

The server is a **Microsoft Azure for Students** virtual machine: no credit card, and $100
of credit for 12 months. Student accounts may only use the regions in their **Allowed
resource deployment regions** policy (Portal → Policy → Authoring → Assignments); for this
project they were East Asia, Germany West Central, Austria East, Korea Central and Denmark
East. The free B1s size wasn't available in any of them, so the server is a
**Standard_B2ats_v2** (2 cores, 1 GB memory) in **East Asia**, paid from the credit:
about $9.56 a month for the VM, roughly $13–16 with disk and IP, so the credit lasts about
6–7 months. The setup script adds swap memory so 1 GB is enough. (Oracle Cloud's Always
Free server also works; see the end.)

The read-only showcase on Vercel (netreplay.vercel.app, sample data) is separate and
stays as it is.

| Step | Where | Time |
|---|---|---|
| 1. Activate Azure for Students | browser | 10 min |
| 2. Make an SSH key | your VM | 1 min |
| 3. Create the server | browser | 10 min |
| 4. Connect and run the setup script | your VM | 30–40 min |
| 5. Point netreplay.me at the server and switch on HTTPS | browser + server | 15 min |

## 1. Activate Azure for Students

1. Go to **education.github.com/pack**, find **Microsoft Azure** and click **Get access by
   connecting your GitHub account on Microsoft Azure**.
2. Sign in with a Microsoft account (or create one), and follow the steps. If it asks to
   verify you're a student, use your university email or let it check through GitHub.
3. When it's done, **portal.azure.com** shows a subscription called **Azure for Students**.

No card is asked for. If the credit runs out, things stop; nothing is charged.

## 2. Make an SSH key (on your VM)

```bash
ssh-keygen -t ed25519 -f ~/.ssh/netreplay_cloud -N ""
cat ~/.ssh/netreplay_cloud.pub
```

Copy the line that `cat` prints; it starts with `ssh-ed25519`. Never share the other
file (`~/.ssh/netreplay_cloud`, without `.pub`).

## 3. Create the server

In **portal.azure.com**:

1. Search for **Virtual machines** → **Create** → **Azure virtual machine**.
2. **Basics** tab:
   - **Subscription:** Azure for Students. **Resource group:** Create new → `netreplay`.
   - **Virtual machine name:** `netreplay`.
   - **Region:** one of your allowed regions; **(Asia Pacific) East Asia** for this project.
   - **Image:** **Ubuntu Server 24.04 LTS - x64 Gen2**.
   - **Size:** **See all sizes** → Group by **None** → search **B1s**; if it's greyed out
     ("NotAvailableForSubscription"), search **B2** and pick **Standard_B2ats_v2**.
     Leave **Run with Azure Spot discount** unticked.
   - **Authentication type:** SSH public key. **Username:** `azureuser`.
     **SSH public key source:** Use existing public key → paste the line from step 2.
   - **Public inbound ports:** Allow selected ports → tick **SSH (22)**, **HTTP (80)** and
     **HTTPS (443)**.
3. **Disks** tab: **OS disk type:** Standard SSD.
4. Click **Review + create** → **Create**. When it says "Your deployment is complete",
   click **Go to resource** and copy the **Public IP address**.

## 4. Connect and run the setup script

From your VM's terminal (replace `<IP>` with the public IP):

```bash
ssh -i ~/.ssh/netreplay_cloud azureuser@<IP>
```

Type `yes` the first time. You're now on the cloud server. Then:

```bash
git clone https://github.com/warishadev/NETREPLAY.git
cd NETREPLAY
bash deploy/cloud/setup.sh
```

If the repository is private, `git clone` asks for a username and password: give your
GitHub username and your fine-grained token as the password.

The script takes 30–40 minutes on the small server. It adds swap memory; installs
Mininet, Open vSwitch, iperf3, Python and Node.js; checks that Mininet works; sets up the
backend as a service that starts on its own; builds the app; sets up nginx; and loads the
demo topologies and recorded runs (they become the shared, read-only demos).

When it finishes, open **http://&lt;IP&gt;** to check it works.

## 5. Point netreplay.me at the server and switch on HTTPS

1. In **Namecheap** → **Domain List** → **netreplay.me** → **Manage** → **Advanced DNS**.
2. Delete any existing records for `@` and `www` (parking page, URL redirect).
3. **Add new record** → **A Record**: Host `@`, Value = the server's IP, TTL Automatic.
   Add another **A Record**: Host `www`, same IP. Save each with the ✓.
4. Wait 5–15 minutes, then on the server:

   ```bash
   cd ~/NETREPLAY
   bash deploy/cloud/enable-https.sh netreplay.me
   ```

5. Open **https://netreplay.me**. The dot at the top right should be green.
   Try "r1-r2 link failure" on demo-9node: it runs for about 37 s and recovers in about
   2.2 s.

## Keeping it up to date

After you push changes to GitHub, on the server:

```bash
ssh -i ~/.ssh/netreplay_cloud azureuser@<IP>
cd NETREPLAY
bash deploy/cloud/update.sh
```

The first update after switching from the password version also switches the web server to
public mode by itself.

After changing `deploy/cloud/nginx-netreplay.conf`, apply it with:

```bash
sudo cp deploy/cloud/nginx-netreplay.conf /etc/nginx/sites-available/netreplay
sudo nginx -t && sudo systemctl reload nginx
```

(Do this before `enable-https.sh`, or run `enable-https.sh` again afterwards.)

## If something goes wrong

| What you see | Fix |
|---|---|
| Browser can't reach `http://<IP>` | In Azure: the VM → **Networking** → add inbound port rules for 80 and 443. |
| `Permission denied (publickey)` on ssh | Use `-i ~/.ssh/netreplay_cloud` and the username you chose (`azureuser`). |
| Setup stops at "Quick Mininet test" | Run `sudo modprobe openvswitch`; if that fails, send the error. |
| `npm` is killed during the build | Not enough memory: check `free -m` shows swap, then run the script again. |
| HTTPS script fails | The domain doesn't point to the server yet: check step 5.3, wait, retry. |
| Site loads but the dot is red | `sudo systemctl status netreplay` and `journalctl -u netreplay -n 50` |
| Runs fail with "sudo needs a password" | `cd ~/NETREPLAY && sh backend/scripts/install_sudoers.sh` |
| A run is stuck | `sudo mn -c`, then `sudo systemctl restart netreplay` |
| Public IP changed after a restart | Update the two A records in Namecheap with the new IP. |

## Making the credit last

- Use one VM, keep the size at **Standard_B2ats_v2** (or B1s if it ever becomes
  available), and the disk at **Standard SSD**.
- Check **Cost Management** in the portal now and then.
- To pause it, **Stop** the VM in the portal: a stopped (deallocated) VM uses no compute
  credit; the disk and IP still cost a little. **Start** it again before a demo.
- Azure for Students can be renewed each year while you're a student.
- No card is on file: when the credit runs out, the VM stops; nothing is charged.

## Alternative: Oracle Cloud Always Free

Oracle's Always Free Arm server (2 cores, 12 GB) has more memory and no time limit, but
sign-up needs a card and often fails. If you have an Oracle account: create an instance
with **Canonical Ubuntu 24.04** on **VM.Standard.A1.Flex** (2 OCPUs, 12 GB), add your SSH
key, open ports 80 and 443 in the subnet's **Security List**, then follow steps 4 and 5
above with the user `ubuntu`. The setup script also opens the ports in Oracle's own
server firewall.
