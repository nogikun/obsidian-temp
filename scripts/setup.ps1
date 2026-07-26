#!/usr/bin/env pwsh
<#
.SYNOPSIS
  config/ と .env から .obsidian/ を組み立てる（Windows / PowerShell 7+）。

.DESCRIPTION
  1. .env を読み込む（無ければ .env.example からコピー）
  2. config/obsidian/*.json を .obsidian/ にコピー
  3. config/plugins.json のプラグイン / テーマを GitHub Release から取得
  4. 各プラグインの data.json を配置（*.tpl は ${VAR} を .env の値で置換）

  .obsidian/ は .gitignore 済みの生成物。消して作り直して構わない。

.EXAMPLE
  pwsh scripts/setup.ps1
  pwsh scripts/setup.ps1 -SkipDownload   # 設定ファイルだけ入れ直す
  pwsh scripts/setup.ps1 -Force          # プラグイン本体も再取得する
#>
[CmdletBinding()]
param(
  [switch]$SkipDownload,
  [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Root      = Split-Path -Parent $PSScriptRoot
$ConfigDir = Join-Path $Root 'config'
$SrcDir    = Join-Path $ConfigDir 'obsidian'
$DestDir   = Join-Path $Root '.obsidian'

function Write-Step  { param([string]$m) Write-Host "==> $m" -ForegroundColor Cyan }
function Write-Info  { param([string]$m) Write-Host "    $m" -ForegroundColor DarkGray }
function Write-Warn2 { param([string]$m) Write-Host "  ! $m" -ForegroundColor Yellow }

# -----------------------------------------------------------------------------
# .env
# -----------------------------------------------------------------------------
function Read-DotEnv {
  param([string]$Path)
  $vars = @{}
  if (-not (Test-Path $Path)) { return $vars }
  foreach ($line in Get-Content $Path) {
    $t = $line.Trim()
    if ($t -eq '' -or $t.StartsWith('#')) { continue }
    $i = $t.IndexOf('=')
    if ($i -lt 1) { continue }
    $k = $t.Substring(0, $i).Trim()
    $v = $t.Substring($i + 1).Trim()
    if ($v.Length -ge 2 -and (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'")))) {
      $v = $v.Substring(1, $v.Length - 2)
    }
    $vars[$k] = $v
  }
  return $vars
}

$EnvPath = Join-Path $Root '.env'
if (-not (Test-Path $EnvPath)) {
  Write-Warn2 '.env が無いので .env.example からコピーします（キーは空のまま）'
  Copy-Item (Join-Path $Root '.env.example') $EnvPath
}
$EnvVars = Read-DotEnv $EnvPath
Write-Step (".env を読み込みました（{0} 変数）" -f $EnvVars.Count)

# ${VAR} を .env の値で置換する。未定義は空文字。
function Expand-Template {
  param([string]$Text)
  return [regex]::Replace($Text, '\$\{([A-Za-z_][A-Za-z0-9_]*)\}', {
    param($m)
    $key = $m.Groups[1].Value
    if ($EnvVars.ContainsKey($key)) { return $EnvVars[$key] }
    return ''
  })
}

function Remove-Prop {
  param($Obj, [string]$Name)
  if ($null -ne $Obj -and $Obj.PSObject.Properties.Name -contains $Name) {
    $Obj.PSObject.Properties.Remove($Name)
  }
}

# テンプレート展開後の後始末（空欄のまま残すと壊れる項目を落とす）
function Format-PluginData {
  param([string]$Id, $Data)

  Remove-Prop $Data '$comment'

  switch ($Id) {
    'copilot' {
      # 未設定のカスタムモデル（name が空）は丸ごと削除する
      $models = @($Data.activeModels | Where-Object { $_.name -and $_.name.Trim() -ne '' })
      foreach ($m in $models) { Remove-Prop $m '$comment' }
      $Data.activeModels = $models
    }
    'obsidian-local-rest-api' {
      # apiKey が空ならキーごと削除 → プラグインが初回起動時に自動生成する
      if (-not $Data.apiKey -or $Data.apiKey.Trim() -eq '') { Remove-Prop $Data 'apiKey' }
    }
  }
  return $Data
}

# -----------------------------------------------------------------------------
# GitHub Release
# -----------------------------------------------------------------------------
$UA = 'obsidian-vault-template'
$GhHeaders = @{ 'User-Agent' = $UA; 'Accept' = 'application/vnd.github+json' }
$GhToken = if ($EnvVars.ContainsKey('GITHUB_TOKEN') -and $EnvVars['GITHUB_TOKEN']) { $EnvVars['GITHUB_TOKEN'] } else { $env:GITHUB_TOKEN }
if ($GhToken) { $GhHeaders['Authorization'] = "Bearer $GhToken" }

function Get-GhRelease {
  param([string]$Repo, [string]$Version)
  foreach ($tag in @($Version, "v$Version")) {
    try {
      return Invoke-RestMethod "https://api.github.com/repos/$Repo/releases/tags/$tag" -Headers $GhHeaders
    } catch { }
  }
  Write-Warn2 "$Repo : タグ '$Version' が見つからないので latest を使います"
  return Invoke-RestMethod "https://api.github.com/repos/$Repo/releases/latest" -Headers $GhHeaders
}

# Release のアセット（アーカイブ以外）を取得。アーカイブしか無い場合は展開する。
function Save-GhAssets {
  param($Release, [string]$TargetDir)

  New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
  $dl = @{ 'User-Agent' = $UA }
  $plain = @($Release.assets | Where-Object { $_.name -notmatch '\.(zip|tar\.gz|tgz)$' })

  if ($plain.Count -gt 0) {
    foreach ($a in $plain) {
      Invoke-WebRequest $a.browser_download_url -OutFile (Join-Path $TargetDir $a.name) -Headers $dl
    }
    return @($plain | ForEach-Object { $_.name })
  }

  $zip = @($Release.assets | Where-Object { $_.name -match '\.zip$' }) | Select-Object -First 1
  if (-not $zip) { throw "ダウンロードできるアセットがありません: $($Release.html_url)" }
  $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ([System.IO.Path]::GetRandomFileName() + '.zip')
  Invoke-WebRequest $zip.browser_download_url -OutFile $tmp -Headers $dl
  Expand-Archive -Path $tmp -DestinationPath $TargetDir -Force
  Remove-Item $tmp -Force
  return @($zip.name)
}

# -----------------------------------------------------------------------------
# 1. ルート設定ファイル
# -----------------------------------------------------------------------------
Write-Step '.obsidian/ に設定ファイルを配置'
New-Item -ItemType Directory -Force -Path $DestDir | Out-Null
foreach ($f in Get-ChildItem $SrcDir -Filter '*.json' -File) {
  Copy-Item $f.FullName (Join-Path $DestDir $f.Name) -Force
  Write-Info $f.Name
}

# -----------------------------------------------------------------------------
# 2. プラグイン本体 + テーマ
# -----------------------------------------------------------------------------
$Manifest = Get-Content (Join-Path $ConfigDir 'plugins.json') -Raw | ConvertFrom-Json

if ($SkipDownload) {
  Write-Step 'プラグイン / テーマのダウンロードはスキップ（-SkipDownload）'
} else {
  Write-Step ("プラグインを取得（{0} 個）" -f @($Manifest.plugins).Count)
  foreach ($p in $Manifest.plugins) {
    $dir = Join-Path $DestDir "plugins/$($p.id)"
    if ((Test-Path (Join-Path $dir 'main.js')) -and -not $Force) {
      Write-Info "$($p.id) : 取得済みなのでスキップ"
      continue
    }
    try {
      $rel   = Get-GhRelease -Repo $p.repo -Version $p.version
      $names = Save-GhAssets -Release $rel -TargetDir $dir
      Write-Info "$($p.id) $($rel.tag_name) : $($names -join ', ')"
    } catch {
      Write-Warn2 "$($p.id) の取得に失敗: $($_.Exception.Message)"
    }
  }

  Write-Step ("テーマを取得（{0}）" -f $Manifest.theme.name)
  $themeDir = Join-Path $DestDir "themes/$($Manifest.theme.name)"
  if ((Test-Path (Join-Path $themeDir 'theme.css')) -and -not $Force) {
    Write-Info "$($Manifest.theme.name) : 取得済みなのでスキップ"
  } else {
    try {
      $rel   = Get-GhRelease -Repo $Manifest.theme.repo -Version $Manifest.theme.version
      $names = Save-GhAssets -Release $rel -TargetDir $themeDir
      Write-Info "$($Manifest.theme.name) $($rel.tag_name) : $($names -join ', ')"
    } catch {
      Write-Warn2 "テーマの取得に失敗: $($_.Exception.Message)"
    }
  }
}

# -----------------------------------------------------------------------------
# 3. プラグイン設定（data.json / data.json.tpl）
# -----------------------------------------------------------------------------
Write-Step 'プラグイン設定を配置'
$SrcPluginDir = Join-Path $SrcDir 'plugins'
if (Test-Path $SrcPluginDir) {
  foreach ($d in Get-ChildItem $SrcPluginDir -Directory) {
    $target = Join-Path $DestDir "plugins/$($d.Name)"
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    $out   = Join-Path $target 'data.json'
    $tpl   = Join-Path $d.FullName 'data.json.tpl'
    $plain = Join-Path $d.FullName 'data.json'

    if (Test-Path $tpl) {
      $json = Expand-Template (Get-Content $tpl -Raw) | ConvertFrom-Json
      $json = Format-PluginData -Id $d.Name -Data $json
      $json | ConvertTo-Json -Depth 30 | Set-Content $out -Encoding utf8
      Write-Info "$($d.Name)/data.json（テンプレート展開）"
    } elseif (Test-Path $plain) {
      Copy-Item $plain $out -Force
      Write-Info "$($d.Name)/data.json"
    }
  }
}

Write-Host ''
Write-Host 'セットアップ完了。Obsidian の「フォルダを Vault として開く」で次を開いてください:' -ForegroundColor Green
Write-Host "  $Root" -ForegroundColor Green
