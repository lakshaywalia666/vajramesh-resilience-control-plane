# Gateway access runbook

## Connection

- Host: `192.168.1.18`
- User: `lw`
- Interface: `wlo1`
- Address: `192.168.1.18/24`
- Default gateway and DNS: `192.168.1.1`
- Local private key: `%USERPROFILE%\.ssh\vajramesh_gateway_ed25519`

Use the project wrapper:

```powershell
./scripts/gateway.ps1 Test
./scripts/gateway.ps1 Preflight
./scripts/gateway.ps1 Shell
```

Direct access if the wrapper is unavailable:

```powershell
ssh -i $env:USERPROFILE\.ssh\vajramesh_gateway_ed25519 -o IdentitiesOnly=yes lw@192.168.1.18
```

## SSH security state

The dedicated Ed25519 key is installed. Password authentication and keyboard-interactive authentication are disabled for SSH, and root SSH login is disabled. The server drop-in is:

```text
/etc/ssh/sshd_config.d/60-vajramesh-hardening.conf
```

Do not copy the private key into the repository, gateway, cloud VM, or chat.

## Password storage

The intended rotated sudo password is stored as a Windows DPAPI-protected SecureString at:

```text
%USERPROFILE%\.vajramesh\secrets\gateway-lw-password.clixml
```

It can only be decrypted by the same Windows user on the same machine. Never commit or copy this file.

## Local-console recovery required

The initial automated password rotation crossed a Windows CRLF boundary and left sudo with an unrecoverable password value. SSH key access is unaffected. Because the current password is unknown, an ordinary `passwd` command as `lw` is insufficient.

At the gateway's physical keyboard:

1. Reboot and open GRUB (`Esc` on most UEFI systems, or hold `Shift` on legacy BIOS).
2. Select **Advanced options for Ubuntu**.
3. Select the current kernel's **recovery mode** entry.
4. Select **root — Drop to root shell prompt**.
5. Run:

```bash
mount -o remount,rw /
passwd lw
sync
reboot
```

Choose a new password interactively. Do not send it through chat. After the normal boot, update the local DPAPI record from a private PowerShell prompt on the Dell:

```powershell
$secure = Read-Host 'New gateway sudo password' -AsSecureString
$secure | Export-Clixml "$env:USERPROFILE\.vajramesh\secrets\gateway-lw-password.clixml"
```

Then verify locally:

```bash
su - lw
sudo -k true
```

## Static-IP rollback

The pre-change Netplan profile is retained on the gateway as:

```text
/etc/netplan/90-NM-43c78558-8640-4b48-9808-867a08eb7c9e.yaml.vajramesh-before-static-ip
```

Rollback requires local console or working sudo access. Do not restore it remotely unless another management path is already verified.

## Bootstrap gate

Run the root bootstrap only after `Preflight` passes and sudo is verified:

```powershell
./scripts/gateway.ps1 Bootstrap
```

The bootstrap installs only K3s prerequisites and creates VajraMesh directories. It does not install K3s, open firewall ports, or activate paid/cloud resources.

## K3s installation

The installation is split into auditable, rerunnable stages:

```powershell
./scripts/gateway.ps1 PrepareK3s
./scripts/gateway.ps1 InstallK3s
./scripts/gateway.ps1 VerifyK3s
./scripts/gateway.ps1 FetchKubeconfig
```

The current pin is `v1.36.2+k3s1`. The installer downloads the official binary and release checksum, verifies it, then uses the matching tagged install script. The base cluster uses SQLite and Flannel, encrypts Kubernetes secrets at rest, and omits bundled Traefik and ServiceLB until the ingress design is selected.

Preparation disables swap for the control-plane node. The original file is retained at:

```text
/etc/fstab.vajramesh-before-k3s
```

The kubeconfig is stored outside the repository at `%USERPROFILE%\.vajramesh\kubeconfigs\gateway.yaml` with a user-only ACL. Use `./scripts/cluster.ps1 Status` to test it.
