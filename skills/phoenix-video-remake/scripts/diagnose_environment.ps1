[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

function Find-CommandInfo {
    param([string]$Name)
    $command = Get-Command $Name -ErrorAction SilentlyContinue
    [ordered]@{
        found = [bool]$command
        path = if ($command) { $command.Source } else { $null }
    }
}

function Test-ConfiguredEnvironmentValue {
    param([string]$Name)
    $value = [Environment]::GetEnvironmentVariable($Name, 'Process')
    if ([string]::IsNullOrWhiteSpace($value)) {
        $value = [Environment]::GetEnvironmentVariable($Name, 'User')
    }
    return -not [string]::IsNullOrWhiteSpace($value)
}

$drives = [System.IO.DriveInfo]::GetDrives() | Where-Object { $_.IsReady } | ForEach-Object {
    [ordered]@{
        name = $_.Name
        free_gb = [math]::Round($_.AvailableFreeSpace / 1GB, 1)
    }
}

$videoControllers = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Video\*\0000' -ErrorAction SilentlyContinue |
    Where-Object { $_.DriverDesc } |
    ForEach-Object {
        [ordered]@{
            name = $_.DriverDesc
            provider = $_.ProviderName
            driver = $_.DriverVersion
        }
    }

$result = [ordered]@{
    generated_at = (Get-Date).ToString('o')
    commands = [ordered]@{
        ffmpeg = Find-CommandInfo 'ffmpeg'
        ffprobe = Find-CommandInfo 'ffprobe'
        python = Find-CommandInfo 'python'
        yt_dlp = Find-CommandInfo 'yt-dlp'
        whisper = Find-CommandInfo 'whisper'
        arkcli = Find-CommandInfo 'arkcli'
        dreamina = Find-CommandInfo 'dreamina'
        git = Find-CommandInfo 'git'
        gh = Find-CommandInfo 'gh'
    }
    video_controllers = @($videoControllers)
    storage = @($drives)
    comfyui_8188_listening = [bool](Get-NetTCPConnection -State Listen -LocalPort 8188 -ErrorAction SilentlyContinue)
    credentials = [ordered]@{
        minimax_api_key = Test-ConfiguredEnvironmentValue 'MINIMAX_API_KEY'
        ark_api_key = Test-ConfiguredEnvironmentValue 'ARK_API_KEY'
    }
}

$result | ConvertTo-Json -Depth 6
