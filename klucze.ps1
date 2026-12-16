# Uruchamia Michał (raz). Wpisuje klucze z Mety prosto do ukrytych ustawień repo na GitHubie.
# Klucze nie są nigdzie zapisywane ani pokazywane.
$ErrorActionPreference = 'Stop'
$repo = 'michalrec1-boop/bukomat-story'
$gh = 'C:\Program Files\GitHub CLI\gh.exe'
$G = 'https://graph.facebook.com/v23.0'
function Get-Plain($s) { [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)) }

$appId  = Read-Host 'Identyfikator aplikacji (App ID)'
$secret = Get-Plain (Read-Host 'Klucz tajny aplikacji (App secret)' -AsSecureString)
$short  = Get-Plain (Read-Host 'Token z Graph API Explorer' -AsSecureString)

$ll = (Invoke-RestMethod "$G/oauth/access_token?grant_type=fb_exchange_token&client_id=$appId&client_secret=$secret&fb_exchange_token=$short").access_token
$strony = (Invoke-RestMethod "$G/me/accounts?fields=name,access_token,instagram_business_account{username}&limit=50&access_token=$ll").data

$mapa = @{ 'bukomat.app' = 'BUKOMAT'; 'michalrecstudio' = 'MRS' }
$ok = 0
foreach ($s in $strony) {
  $ig = $s.instagram_business_account
  if (-not $ig) { continue }
  $n = $mapa[$ig.username]
  if (-not $n) { Write-Host "Pomijam @$($ig.username) ($($s.name))"; continue }
  & $gh secret set "IG_$n" --repo $repo --body $ig.id
  & $gh secret set "TOKEN_$n" --repo $repo --body $s.access_token
  Write-Host "Zapisano klucze dla @$($ig.username)" -ForegroundColor Green
  $ok++
}
if ($ok -lt 2) { Write-Host "Uwaga: znaleziono $ok z 2 kont. Daj znać Claude'owi." -ForegroundColor Yellow }
else { Write-Host 'Gotowe. Możesz zamknąć to okno.' -ForegroundColor Green }
