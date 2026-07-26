#!/usr/bin/env pwsh
<#
.SYNOPSIS
  Obsidian で変更した設定を config/ に取り込む（テンプレート更新用）。

.DESCRIPTION
  .obsidian/ 直下の設定ファイルのうち、シークレットを含まないものだけを
  config/obsidian/ にコピーバックする。

  プラグインの data.json は「APIキーが混ざりうる」ため意図的に対象外。
  それらを更新したいときは config/obsidian/plugins/<id>/ を手で編集し、
  秘密情報は ${VAR} にして .env.example に項目を足すこと。

  取り込み対象外（ユーザー固有 / 端末固有のため）:
    workspace.json, workspace-mobile.json, hotkeys.json
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Root    = Split-Path -Parent $PSScriptRoot
$SrcDir  = Join-Path $Root '.obsidian'
$DestDir = Join-Path $Root 'config/obsidian'

$Tracked = @(
  'app.json',
  'appearance.json',
  'community-plugins.json',
  'core-plugins.json',
  'graph.json',
  'types.json',
  'webviewer.json'
)

if (-not (Test-Path $SrcDir)) {
  Write-Host '.obsidian/ がありません。先に `task setup` を実行してください。' -ForegroundColor Yellow
  exit 1
}

foreach ($name in $Tracked) {
  $src = Join-Path $SrcDir $name
  if (Test-Path $src) {
    Copy-Item $src (Join-Path $DestDir $name) -Force
    Write-Host "    $name" -ForegroundColor DarkGray
  }
}

Write-Host ''
Write-Host '取り込み完了。`git diff config/` で内容を確認してからコミットしてください。' -ForegroundColor Green
Write-Host 'プラグインの data.json は対象外です（APIキー混入を防ぐため）。' -ForegroundColor DarkGray
