param([Parameter(Mandatory = $true)][string]$Root)
$ErrorActionPreference = 'Stop'
Copy-Item (Join-Path $PSScriptRoot 'Dockerfile') (Join-Path $Root 'ub-loader\Dockerfile') -Force
Copy-Item (Join-Path $PSScriptRoot '.dockerignore') (Join-Path $Root 'ub-loader\.dockerignore') -Force
Copy-Item (Join-Path $PSScriptRoot 'answers.txt') (Join-Path $Root 'answers.txt') -Force
