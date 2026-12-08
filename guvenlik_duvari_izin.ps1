# OrionMail – Yerel Wi-Fi (Özel Ağ) üzerinden telefondan PWA erişimi için güvenlik duvarı kuralı
# Yönetici (Administrator) PowerShell penceresinde bir kez çalıştırın:
#   powershell -ExecutionPolicy Bypass -File .\guvenlik_duvari_izin.ps1

param(
    [int]$Port = 8765
)

$ruleName = "OrionMail LAN PWA (TCP $Port)"
Remove-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
New-NetFirewallRule `
    -DisplayName $ruleName `
    -Direction Inbound `
    -Action Allow `
    -Protocol TCP `
    -LocalPort $Port `
    -Profile Private `
    | Out-Null

Write-Host "Guvenlik duvari kurali eklendi: $ruleName (Yalnizca Ozel/Ofis Wi-Fi agi)" -ForegroundColor Green
