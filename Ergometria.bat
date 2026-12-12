@echo off
title Ergometria CDB - deixe esta janela aberta
set "ERGO_SELF=%~f0"
powershell -NoProfile -STA -Command "$s=[IO.File]::ReadAllText($env:ERGO_SELF); Invoke-Expression $s.Substring($s.LastIndexOf('#PS-START'))"
if errorlevel 1 pause
exit /b
#PS-START
# Lancador unico da ergometria: abre o ErgoPC, serve o gerador de laudos em localhost,
# le os exames do banco do ErgoPC (somente leitura) e coloca o laudo em RTF na area de transferencia.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $env:ERGO_SELF
$port = 47600
$base = "http://localhost:$port/"
$test = [bool]$env:ERGO_TEST   # teste fora do Windows: sem navegador, sem ErgoPC, clipboard vira arquivo

function Read-Ini($path) {
  $ini = @{}; $sec = ''
  foreach ($line in [IO.File]::ReadAllLines($path, [Text.Encoding]::Default)) {
    if ($line -match '^\s*\[(.+?)\]\s*$') { $sec = $matches[1].ToLower() }
    elseif ($line -match '^\s*([^=;#]+?)\s*=\s*(.*?)\s*$') { $ini[$sec + '.' + $matches[1].ToLower()] = $matches[2] }
  }
  $ini
}

# ergometria.ini (opcional, ao lado deste arquivo) sobrepoe o que e detectado sozinho
$cfg = @{}
$cfgFile = Join-Path $here 'ergometria.ini'
if (Test-Path -LiteralPath $cfgFile) { $cfg = Read-Ini $cfgFile }
# PACS Swap do CDB (rede interna); [sistemas] pacs= no ergometria.ini troca o endereco
$pacs = if ($cfg.ContainsKey('sistemas.pacs')) { $cfg['sistemas.pacs'] } else { 'http://10.50.35.84/pacsswap/cgi/pswp.exe' }

function Get-ErgoExe {
  $c = @($cfg['ergopc.exe'])
  foreach ($pf in ${env:ProgramFiles(x86)}, $env:ProgramFiles) { if ($pf) { $c += Join-Path $pf 'Micromed\ErgoPC\ErgoPC.exe' } }
  $c | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
}

function Get-Isql {
  $c = @($cfg['ergopc.isql'])
  foreach ($k in 'HKLM:\SOFTWARE\Firebird Project\Firebird Server\Instances', 'HKLM:\SOFTWARE\WOW6432Node\Firebird Project\Firebird Server\Instances') {
    try { $c += Join-Path (Get-ItemProperty -LiteralPath $k).DefaultInstance 'bin\isql.exe' } catch {}
  }
  foreach ($pf in ${env:ProgramFiles(x86)}, $env:ProgramFiles) {
    if ($pf) { $c += @(Get-ChildItem -Path (Join-Path $pf 'Firebird\*\bin\isql.exe') -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }) }
  }
  $hit = $c | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
  if (-not $hit) { throw 'isql.exe do Firebird nao encontrado. Informe o caminho em ergometria.ini: [ergopc] isql=...' }
  $hit
}

# O ErgoPC guarda o caminho do banco em %PUBLIC%\Micromed\ErgoPC\DBC.INI ([DataBase] Tipo, Ip, Local)
function Get-Banco {
  if ($cfg['ergopc.banco']) { return $cfg['ergopc.banco'] }
  $dbc = Join-Path ([string]$env:PUBLIC) 'Micromed\ErgoPC\DBC.INI'
  if (-not (Test-Path -LiteralPath $dbc)) { throw ('Configuracao do ErgoPC nao encontrada em ' + $dbc + '. Informe o banco em ergometria.ini: [ergopc] banco=...') }
  $d = Read-Ini $dbc
  $local = $d['database.local']
  if (-not $local) { throw ('DBC.INI sem o caminho do banco: ' + $dbc) }
  if ($d['database.tipo'] -eq 'Rede') { return $d['database.ip'] + ':' + $local }
  if (-not [IO.Path]::IsPathRooted($local)) { $exe = Get-ErgoExe; if ($exe) { $local = Join-Path (Split-Path -Parent $exe) $local } }
  $local
}

$sql = @'
SET LIST ON;
SET TRANSACTION READ ONLY;
SELECT FIRST 40 E.NUMEROEXAME, E.DATA, E.HORA, P.NOME, G.IDADE, G.PROTOCOLO, G.DURACAODAPROVA,
  G.FCMAXAVAL, G.FCMAXPREV, G.FCPREESF, G.PSPREESF, G.PDPREESF, G.PSMAX, G.PDMAX, G.METMAXAVAL, G.VO2MAX
FROM EXAMES E
JOIN PACIENTES P ON P.NUMERO = E.NUMEROPACIENTE
LEFT JOIN ERGOMETRIAS G ON G.NUMEROEXAME = E.NUMEROEXAME
WHERE E.TIPOEXAME = 'ERGOMETRIA'
ORDER BY E.DATA DESC, E.HORA DESC;
'@

# Devolve a saida crua do isql; quem interpreta e o gerador (parseIsql)
function Get-Exames {
  $sqlFile = [IO.Path]::GetTempFileName()
  try {
    [IO.File]::WriteAllText($sqlFile, $sql, [Text.Encoding]::ASCII)
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = Get-Isql
    $psi.Arguments = '-i "' + $sqlFile + '" "' + (Get-Banco) + '"'
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::GetEncoding(1252)
    # usuario e senha padrao do ErgoPC (dbxdrivers.ini); vao por variavel de ambiente, nao pela linha de comando
    $psi.EnvironmentVariables['ISC_USER'] = if ($cfg['ergopc.usuario']) { $cfg['ergopc.usuario'] } else { 'SYSDBA' }
    $psi.EnvironmentVariables['ISC_PASSWORD'] = if ($cfg['ergopc.senha']) { $cfg['ergopc.senha'] } else { 'masterkey' }
    $p = [Diagnostics.Process]::Start($psi)
    $out = $p.StandardOutput.ReadToEndAsync()
    $err = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit(20000)) { try { $p.Kill() } catch {}; throw 'O banco do ErgoPC nao respondeu em 20 s.' }
    if ($err.Result.Trim() -and -not $out.Result.Trim()) { throw ('Firebird: ' + $err.Result.Trim()) }
    $out.Result
  } finally { Remove-Item -LiteralPath $sqlFile -Force -ErrorAction SilentlyContinue }
}

function Set-LaudoClipboard($rtf) {
  if (-not $rtf.TrimEnd().EndsWith('}') -or -not $rtf.StartsWith('{\rtf')) { throw 'RTF incompleto.' }
  if ($test) { [IO.File]::WriteAllText($env:ERGO_TEST, $rtf, [Text.Encoding]::ASCII); return }
  $box = New-Object System.Windows.Forms.RichTextBox
  $box.Rtf = $rtf
  $txt = $box.Text -replace "`r?`n", "`r`n"
  $box.Dispose()
  $data = New-Object System.Windows.Forms.DataObject
  $data.SetData([System.Windows.Forms.DataFormats]::Rtf, $rtf)
  $data.SetData([System.Windows.Forms.DataFormats]::UnicodeText, $txt)
  [System.Windows.Forms.Clipboard]::SetDataObject($data, $true, 10, 100)
  [console]::Beep(880, 120)
}

function Send-Text($ctx, $status, $type, $text) {
  $bytes = [Text.Encoding]::UTF8.GetBytes([string]$text)
  $ctx.Response.StatusCode = $status
  $ctx.Response.ContentType = $type + '; charset=utf-8'
  $ctx.Response.Headers['Cache-Control'] = 'no-store'
  $ctx.Response.ContentLength64 = $bytes.Length
  $ctx.Response.OutputStream.Write($bytes, 0, $bytes.Length)
  $ctx.Response.Close()
}

if (-not $test) { Add-Type -AssemblyName System.Windows.Forms }

# O prefixo localhost so aceita conexoes desta maquina e com Host localhost
$listener = New-Object Net.HttpListener
$listener.Prefixes.Add($base)
try { $listener.Start() } catch {
  $jaAberto = $false
  try { $jaAberto = ((New-Object Net.WebClient).DownloadString($base + 'ping') -eq 'ergometria') } catch {}
  if ($jaAberto) { Start-Process $base; exit 0 }
  Write-Host ('Nao foi possivel abrir a porta ' + $port + ': ' + $_.Exception.Message)
  Write-Host 'Abrindo o gerador sem a ligacao com o ErgoPC.'
  Start-Process (Join-Path $here 'gerador.html')
  exit 1
}

if (-not $test) {
  $exe = Get-ErgoExe
  if ($exe -and -not (Get-Process -Name 'ErgoPC' -ErrorAction SilentlyContinue)) { Start-Process -FilePath $exe -WorkingDirectory (Split-Path -Parent $exe) }
  Start-Process $base
}
Write-Host ('Ergometria aberta em ' + $base)
Write-Host 'Feche esta janela para encerrar.'

while ($listener.IsListening) {
  $ctx = $listener.GetContext()
  try {
    $req = $ctx.Request
    $route = $req.HttpMethod + ' ' + $req.Url.AbsolutePath
    if ($route -eq 'GET /') {
      Send-Text $ctx 200 'text/html' ([IO.File]::ReadAllText((Join-Path $here 'gerador.html'), [Text.Encoding]::UTF8))
    } elseif ($route -eq 'GET /ping') {
      Send-Text $ctx 200 'text/plain' 'ergometria'
    } elseif ($route -eq 'GET /config') {
      Send-Text $ctx 200 'application/json' ('{"pacs":"' + $pacs.Replace('\','\\').Replace('"','\"') + '"}')
    } elseif ($route -eq 'GET /exames') {
      Send-Text $ctx 200 'text/plain' (Get-Exames)
    } elseif ($route -eq 'POST /clipboard' -and $req.Headers['X-Ergo'] -eq '1') {
      # o cabecalho X-Ergo impede que outra pagina aberta no navegador grave na area de transferencia
      $reader = New-Object IO.StreamReader($req.InputStream, [Text.Encoding]::ASCII)
      Set-LaudoClipboard $reader.ReadToEnd()
      Write-Host ((Get-Date).ToString('HH:mm:ss') + '  laudo pronto para colar.')
      Send-Text $ctx 200 'text/plain' 'ok'
    } else {
      Send-Text $ctx 404 'text/plain' 'nao encontrado'
    }
  } catch {
    Write-Host ((Get-Date).ToString('HH:mm:ss') + '  ' + $_.Exception.Message)
    try { Send-Text $ctx 500 'text/plain' $_.Exception.Message } catch {}
  }
}
