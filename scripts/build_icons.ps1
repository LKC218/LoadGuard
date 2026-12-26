# Rebuild the Windows / web assets from the two original vector drawings.
# Requires ImageMagick 7 with SVG support only at build time.
$ErrorActionPreference = 'Stop'
$brand = Join-Path (Split-Path -Parent $PSScriptRoot) 'ui/brand'
$large = Join-Path $brand 'loadguard.svg'
$small = Join-Path $brand 'compact.svg'
$magick = (Get-Command magick -CommandType Application).Source

function Export-LoadGuardAsset([string[]]$Options) {
    & $magick @Options
    if ($LASTEXITCODE) { throw "ImageMagick exited with code $LASTEXITCODE" }
}

$png = Join-Path $brand 'loadguard.png'
Export-LoadGuardAsset @('-background','none','-size','1024x1024',$large,
    '-resize','512x512','-strip','-depth','8',"PNG32:$png")

function Export-LoadGuardIcon([string]$Stem, [string[]]$Ink) {
    $svg = [IO.File]::ReadAllText($small)
    $palette = @('#57FFE4','#7794FF','#65FFEA')
    for ($i = 0; $i -lt $Ink.Count; $i++) {
        $svg = $svg.Replace($palette[$i], $Ink[$i])
    }
    $compact = Join-Path $brand ".$Stem.tmp.svg"
    try {
        [IO.File]::WriteAllText($compact,$svg,[Text.UTF8Encoding]::new($false))
        $job = @('-background','none',$compact,'-write','mpr:mini','+delete')
        if ($Stem -eq 'loadguard') {
            $job += @($png,'-write','mpr:full','+delete')
            $sizes = @(256,128,96,64,48,40,32,28,24,20,16)
        } else {
            $sizes = @(64,48,40,32,28,24,20,16)
        }
        foreach ($n in $sizes) {
            $source = if ($n -ge 32 -and $Stem -eq 'loadguard') { 'mpr:full' } else { 'mpr:mini' }
            $job += @('(',$source,'-resize',"$($n)x$($n)",'-alpha','on','-type','TrueColorAlpha',
                      '-depth','8','-strip',')')
        }
        $job += @('-adjoin',(Join-Path $brand "$Stem.ico"))
        Export-LoadGuardAsset $job
    } finally {
        if (Test-Path -LiteralPath $compact) { Remove-Item -LiteralPath $compact }
    }
}

Export-LoadGuardIcon 'loadguard' @()
Export-LoadGuardIcon 'relief' @('#FFF798','#FF9131','#FFCF5F')
Export-LoadGuardIcon 'danger' @('#FFD6CA','#FF4C78','#FF8193')
Export-LoadGuardIcon 'paused' @('#E7EFFA','#9EABCA','#C6D3E6')
