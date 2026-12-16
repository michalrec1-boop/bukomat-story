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
$pola = 'name,access_token,instagram_business_account{username}'
$strony = @((Invoke-RestMethod "$G/me/accounts?fields=$pola&limit=50&access_token=$ll").data)
# Strony z portfolio firmowego nie zawsze są w /me/accounts – dobieramy je z zakresów tokenu
$dbg = (Invoke-RestMethod "$G/debug_token?input_token=$ll&access_token=$appId|$secret").data
$ids = @($dbg.granular_scopes | Where-Object { $_.scope -eq 'pages_show_list' } | ForEach-Object { $_.target_ids }) | Select-Object -Unique
foreach ($id in $ids) {
  if ($strony.id -contains $id) { continue }
  try { $strony += Invoke-RestMethod "$G/$($id)?fields=$pola&access_token=$ll" } catch { Write-Host "Nie udało się pobrać strony $id" }
}

$mapa = @{ 'bukomat.app' = 'BUKOMAT'; 'michalrecstudio' = 'MRS' }
$ok = 0
foreach ($s in $strony) {
  $ig = $s.instagram_business_account
  if (-not $ig) { continue }
  $n = $mapa[$ig.username]
  if (-not $n) { Write-Host "Pomijam @$($ig.username) ($($s.name))"; continue }
  & $gh secret set "IG_$n" --repo $repo --body $ig.id
  & $gh secret set "TOKEN_$n" --repo $repo --body $s.access_token
  & $gh secret set "FB_$n" --repo $repo --body $s.id
  Write-Host "Zapisano klucze dla @$($ig.username)" -ForegroundColor Green
  $ok++
}
if ($ok -lt 2) { Write-Host "Uwaga: znaleziono $ok z 2 kont. Daj znać Claude'owi." -ForegroundColor Yellow }
else { Write-Host 'Gotowe. Możesz zamknąć to okno.' -ForegroundColor Green }
