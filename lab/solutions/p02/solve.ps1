param([Parameter(Mandatory)][string]$Root)
$repo = Join-Path $Root 'ub-stack'
foreach ($name in 'compose.yaml', 'gate.py', '.gitignore') { Copy-Item (Join-Path $PSScriptRoot $name) (Join-Path $repo $name) -Force }
$answers = "Oracle error the first schema step reported (ORA- and five digits): ORA-12514`n" +
    "Volumes left after docker compose down: 1`nVolumes left after docker compose down -v: 0`n"
[IO.File]::WriteAllText((Join-Path $repo 'answers.txt'), $answers, [Text.UTF8Encoding]::new($false))
exit 0
