# Run ONCE on the owner's laptop (PowerShell). Trusts the self-made ARTITRADE signing certificate for this Windows user only.
# The certificate (ARTITRADE_PC_signer.cer) comes from the same release as the exe; compare the thumbprint printed below with the one in the release notes.
param([string]$Cer = "$PSScriptRoot\ARTITRADE_PC_signer.cer")
$c = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 $Cer
Write-Host "Thumbprint: $($c.Thumbprint)  Subject: $($c.Subject)"
foreach ($store in "TrustedPublisher", "Root") {
  $s = New-Object System.Security.Cryptography.X509Certificates.X509Store $store, "CurrentUser"
  $s.Open("ReadWrite"); $s.Add($c); $s.Close()
}
Write-Host "Trusted for the current Windows user. Windows may ask you to confirm the Root store entry."
