# Push workbuddy-unarmor to GitHub.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\publish.ps1 -User <github-user> [-Repo workbuddy-unarmor]
param(
    [Parameter(Mandatory = $true)][string]$User,
    [string]$Repo = "workbuddy-unarmor",
    [string]$Email = "",
    [string]$Name = "YG"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

function Need($cmd, $hint) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        Write-Host "missing: $cmd" -ForegroundColor Red
        Write-Host $hint
        exit 1
    }
}

Need git "install git from https://git-scm.com/download/win"

if (-not $Email) { $Email = "$User@users.noreply.github.com" }
if (-not (Test-Path ".git")) {
    git init -b main | Out-Null
    Write-Host "initialised repository on branch main"
}
git config user.name  $Name
git config user.email $Email

git add -A
$staged = git diff --cached --name-only
if ($staged) {
    git commit -m "workbuddy-unarmor 0.1.0" | Out-Null
    Write-Host "committed $((git rev-parse --short HEAD))"
} else {
    Write-Host "nothing new to commit"
}

$hasGh = Get-Command gh -ErrorAction SilentlyContinue
if ($hasGh) {
    gh repo view "$User/$Repo" 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        gh repo create "$User/$Repo" --public --source=. --remote=origin --push
        exit $LASTEXITCODE
    }
}

$remote = git remote 2>$null
if ($remote -notcontains "origin") {
    git remote add origin "https://github.com/$User/$Repo.git"
    Write-Host "added remote origin -> https://github.com/$User/$Repo.git"
} else {
    git remote set-url origin "https://github.com/$User/$Repo.git"
}

Write-Host ""
Write-Host "next run:" -ForegroundColor Cyan
Write-Host "  git push -u origin main"
Write-Host ""
Write-Host "if git asks for a password, paste a personal access token (repo scope), not the account password."