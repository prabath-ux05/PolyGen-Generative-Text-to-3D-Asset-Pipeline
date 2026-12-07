<#
.SYNOPSIS
    Portable read-only readiness diagnostic for PolyGen Shap-E neural inference on Windows.

.DESCRIPTION
    Safely inspects OS, RAM, NVIDIA GPU/VRAM (via nvidia-smi), disk space,
    available Python installations, PyTorch/CUDA/Shap-E/CLIP packages,
    and local Shap-E checkpoint cache without downloading files, installing
    packages, modifying settings, or executing inference.

.PARAMETER PythonPath
    Optional explicit path to a python.exe interpreter to inspect first.

.PARAMETER CacheDir
    Optional explicit Shap-E cache directory to check (defaults to
    SHAP_E_CACHE_DIR env var or ~/.cache/shap_e).

.PARAMETER NvidiaSmiCommand
    Optional command or path override for nvidia-smi (useful for testing).

.PARAMETER SkipPythonSearch
    If set, only inspects PythonPath (if provided) and PATH python without
    scanning standard virtualenv directories.
#>
[CmdletBinding()]
param(
    [string]$PythonPath = "",
    [string]$CacheDir = "",
    [string]$NvidiaSmiCommand = "nvidia-smi",
    [switch]$SkipPythonSearch
)

$ErrorActionPreference = "Stop"

$script:CheckResults = New-Object System.Collections.Generic.List[object]

function Add-CheckResult {
    param(
        [string]$Category,
        [string]$Status,
        [string]$Summary
    )
    $script:CheckResults.Add([PSCustomObject]@{
        Category = $Category
        Status   = $Status
        Summary  = $Summary
    })
    $tag = switch ($Status) {
        "PASS"          { "[PASS]" }
        "BLOCKED"       { "[BLOCKED]" }
        "NOT INSTALLED" { "[NOT INSTALLED]" }
        default         { "[$Status]" }
    }
    Write-Output ("  {0,-16} {1}: {2}" -f $tag, $Category, $Summary)
}

function Write-SectionHeader {
    param([string]$Title)
    Write-Output ""
    Write-Output ("=== {0} ===" -f $Title)
}

function Resolve-ProjectRoot {
    if ($PSScriptRoot) {
        return (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
    }
    return (Get-Location).Path
}

function Resolve-ShapECacheDirectory {
    param([string]$ExplicitDir)
    if ($ExplicitDir -and $ExplicitDir.Trim()) {
        return [System.IO.Path]::GetFullPath($ExplicitDir.Trim())
    }
    if ($env:SHAP_E_CACHE_DIR -and $env:SHAP_E_CACHE_DIR.Trim()) {
        return [System.IO.Path]::GetFullPath($env:SHAP_E_CACHE_DIR.Trim())
    }
    return [System.IO.Path]::GetFullPath((Join-Path $HOME ".cache\shap_e"))
}

$projectRoot = Resolve-ProjectRoot
$resolvedCacheDir = Resolve-ShapECacheDirectory -ExplicitDir $CacheDir

Write-Output "PolyGen Neural Runtime Readiness Diagnostic (Read-Only)"
Write-Output ("Timestamp (UTC): {0}" -f ([DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")))
Write-Output ("Project Root   : {0}" -f $projectRoot)

# ---------------------------------------------------------------------------
# 1. Windows OS & Architecture
# ---------------------------------------------------------------------------
Write-SectionHeader "1. Windows OS and Architecture"
try {
    $os = Get-CimInstance -ClassName Win32_OperatingSystem
    $arch = if ($env:PROCESSOR_ARCHITECTURE) { $env:PROCESSOR_ARCHITECTURE } else { $os.OSArchitecture }
    Write-Output ("  OS Name        : {0}" -f $os.Caption)
    Write-Output ("  OS Version     : {0} (Build {1})" -f $os.Version, $os.BuildNumber)
    Write-Output ("  Architecture   : {0}" -f $os.OSArchitecture)
    Write-Output ("  Process Arch   : {0}" -f $arch)
    Add-CheckResult -Category "Operating System" -Status "PASS" -Summary ("{0} ({1}, Build {2})" -f $os.Caption, $os.OSArchitecture, $os.BuildNumber)
} catch {
    Add-CheckResult -Category "Operating System" -Status "BLOCKED" -Summary ("Failed to query OS info: {0}" -f $_.Exception.Message)
}

# ---------------------------------------------------------------------------
# 2. System RAM
# ---------------------------------------------------------------------------
Write-SectionHeader "2. System Physical Memory (RAM)"
try {
    $osMem = Get-CimInstance -ClassName Win32_OperatingSystem
    $totalRamGB = [math]::Round($osMem.TotalVisibleMemorySize / 1MB, 2)
    $freeRamGB  = [math]::Round($osMem.FreePhysicalMemory / 1MB, 2)
    $usedRamGB  = [math]::Round($totalRamGB - $freeRamGB, 2)

    Write-Output ("  Total Physical RAM : {0} GB" -f $totalRamGB)
    Write-Output ("  Used Physical RAM  : {0} GB" -f $usedRamGB)
    Write-Output ("  Free Physical RAM  : {0} GB" -f $freeRamGB)

    if ($freeRamGB -ge 4.0) {
        $note = if ($totalRamGB -lt 15.5) {
            "Free RAM {0} GB (>= 4.0 GB headroom); total RAM {1} GB is below 16 GB planning target" -f $freeRamGB, $totalRamGB
        } else {
            "Total {0} GB, Free {1} GB (>= 4.0 GB safety threshold)" -f $totalRamGB, $freeRamGB
        }
        Add-CheckResult -Category "System RAM" -Status "PASS" -Summary $note
    } else {
        Add-CheckResult -Category "System RAM" -Status "BLOCKED" -Summary ("Free RAM {0} GB is below 4.00 GB pre-inference safety threshold (Total {1} GB)" -f $freeRamGB, $totalRamGB)
    }
} catch {
    Add-CheckResult -Category "System RAM" -Status "BLOCKED" -Summary ("Failed to query RAM: {0}" -f $_.Exception.Message)
}

# ---------------------------------------------------------------------------
# 3. NVIDIA GPU & VRAM (via nvidia-smi)
# ---------------------------------------------------------------------------
Write-SectionHeader "3. GPU and VRAM (nvidia-smi)"
$smiCmd = Get-Command -Name $NvidiaSmiCommand -ErrorAction SilentlyContinue
if (-not $smiCmd) {
    Write-Output ("  nvidia-smi command '{0}' not found." -f $NvidiaSmiCommand)
    Add-CheckResult -Category "NVIDIA GPU (nvidia-smi)" -Status "NOT INSTALLED" -Summary "nvidia-smi unavailable (NVIDIA driver/utility missing or non-NVIDIA GPU)"
} else {
    try {
        $smiLines = & $smiCmd.Source --query-gpu=name,driver_version,memory.total,memory.used,memory.free --format=csv,noheader,nounits 2>&1
        if ($LASTEXITCODE -ne 0 -or -not $smiLines) {
            Add-CheckResult -Category "NVIDIA GPU (nvidia-smi)" -Status "BLOCKED" -Summary ("nvidia-smi failed (exit {0}): {1}" -f $LASTEXITCODE, ($smiLines -join "; "))
        } else {
            $gpuIndex = 0
            foreach ($line in $smiLines) {
                $parts = ($line -split ",") | ForEach-Object { $_.Trim() }
                if ($parts.Count -ge 5) {
                    $gpuName   = $parts[0]
                    $driverVer = $parts[1]
                    $vramTotalMiB = [double]$parts[2]
                    $vramUsedMiB  = [double]$parts[3]
                    $vramFreeMiB  = [double]$parts[4]
                    $vramTotalGB  = [math]::Round($vramTotalMiB / 1024.0, 2)
                    $vramFreeGB   = [math]::Round($vramFreeMiB / 1024.0, 2)

                    Write-Output ("  GPU [{0}]        : {1}" -f $gpuIndex, $gpuName)
                    Write-Output ("  Driver Version : {0}" -f $driverVer)
                    Write-Output ("  VRAM Total     : {0} MiB ({1} GB)" -f $vramTotalMiB, $vramTotalGB)
                    Write-Output ("  VRAM Used      : {0} MiB" -f $vramUsedMiB)
                    Write-Output ("  VRAM Free      : {0} MiB ({1} GB)" -f $vramFreeMiB, $vramFreeGB)

                    $vramNote = if ($vramTotalMiB -lt 6144) {
                        "{0} detected ({1} MiB total, {2} MiB free; below 6-8 GB planning target, expect slow paging or tight VRAM)" -f $gpuName, $vramTotalMiB, $vramFreeMiB
                    } else {
                        "{0} detected ({1} MiB total, {2} MiB free)" -f $gpuName, $vramTotalMiB, $vramFreeMiB
                    }
                    Add-CheckResult -Category ("GPU [{0}]" -f $gpuIndex) -Status "PASS" -Summary $vramNote
                } else {
                    Add-CheckResult -Category ("GPU [{0}]" -f $gpuIndex) -Status "BLOCKED" -Summary ("Unexpected nvidia-smi output: {0}" -f $line)
                }
                $gpuIndex++
            }
        }
    } catch {
        Add-CheckResult -Category "NVIDIA GPU (nvidia-smi)" -Status "BLOCKED" -Summary ("Failed running nvidia-smi: {0}" -f $_.Exception.Message)
    }
}

# ---------------------------------------------------------------------------
# 4. Disk Space (Project & Cache Drives)
# ---------------------------------------------------------------------------
Write-SectionHeader "4. Free Disk Space"
$drivesChecked = @{}
$pathTargets = @(
    [PSCustomObject]@{ Label = "Project Drive"; Path = $projectRoot },
    [PSCustomObject]@{ Label = "Cache Drive";   Path = $resolvedCacheDir }
)

foreach ($target in $pathTargets) {
    try {
        $rootPath = [System.IO.Path]::GetPathRoot($target.Path)
        $driveLetter = if ($rootPath) { $rootPath.TrimEnd("\") } else { "" }
        $driveInfo = [System.IO.DriveInfo]::new($rootPath)
        $freeGB  = [math]::Round($driveInfo.AvailableFreeSpace / 1GB, 2)
        $totalGB = [math]::Round($driveInfo.TotalSize / 1GB, 2)

        Write-Output ("  {0,-14} : {1} (Free: {2} GB / Total: {3} GB)" -f $target.Label, $driveLetter, $freeGB, $totalGB)

        if (-not $drivesChecked.ContainsKey($driveLetter)) {
            $drivesChecked[$driveLetter] = $true
            if ($freeGB -ge 10.0) {
                Add-CheckResult -Category ("Disk ({0})" -f $driveLetter) -Status "PASS" -Summary ("{0} GB free of {1} GB" -f $freeGB, $totalGB)
            } else {
                Add-CheckResult -Category ("Disk ({0})" -f $driveLetter) -Status "BLOCKED" -Summary ("Only {0} GB free on {1}; low space for checkpoints/pagefile/exports" -f $freeGB, $driveLetter)
            }
        }
    } catch {
        Add-CheckResult -Category ("Disk ({0})" -f $target.Label) -Status "BLOCKED" -Summary ("Failed to inspect disk for {0}: {1}" -f $target.Path, $_.Exception.Message)
    }
}

# ---------------------------------------------------------------------------
# 5. Python Installations & Runtime Packages
# ---------------------------------------------------------------------------
Write-SectionHeader "5. Python Installations, PyTorch/CUDA, Shap-E and CLIP"

$candidatePaths = New-Object System.Collections.Generic.List[string]
function Add-PythonCandidate {
    param([string]$ExePath)
    if (-not $ExePath -or -not (Test-Path -LiteralPath $ExePath -PathType Leaf)) {
        return
    }
    # Skip Microsoft Store App Execution Alias stubs that redirect to Store
    if ($ExePath -match "\\Microsoft\\WindowsApps\\") {
        return
    }
    try {
        $resolved = (Resolve-Path -LiteralPath $ExePath).Path
        if (-not $candidatePaths.Contains($resolved)) {
            $candidatePaths.Add($resolved)
        }
    } catch {
    }
}

if ($PythonPath -and $PythonPath.Trim()) {
    Add-PythonCandidate -ExePath $PythonPath.Trim()
}

foreach ($cmdName in @("python", "python3")) {
    $cmds = Get-Command -Name $cmdName -All -ErrorAction SilentlyContinue
    foreach ($c in $cmds) {
        if ($c.Source) {
            Add-PythonCandidate -ExePath $c.Source
        }
    }
}

if (-not $SkipPythonSearch) {
    $pyLauncher = Get-Command -Name "py" -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        try {
            $pyList = & $pyLauncher.Source -0p 2>$null
            foreach ($line in $pyList) {
                if ($line -match "([A-Za-z]:\\[^\r\n]+\.exe)") {
                    Add-PythonCandidate -ExePath $matches[1].Trim()
                }
            }
        } catch {
        }
    }

    $venvGlobPatterns = @(
        (Join-Path $env:USERPROFILE ".virtualenvs\*\Scripts\python.exe"),
        (Join-Path $projectRoot ".venv\Scripts\python.exe"),
        (Join-Path $projectRoot "venv\Scripts\python.exe")
    )
    foreach ($pattern in $venvGlobPatterns) {
        Get-Item -Path $pattern -ErrorAction SilentlyContinue | ForEach-Object {
            Add-PythonCandidate -ExePath $_.FullName
        }
    }
}

$probeScript = @'
import importlib, json, sys

info = {
    "python": sys.version.split()[0],
    "executable": sys.executable,
    "packages": {},
    "cuda_available": False,
    "cuda_device": None,
}

def probe_pkg(mod_name):
    try:
        mod = importlib.import_module(mod_name)
        ver = getattr(mod, "__version__", "installed")
        return {"installed": True, "version": str(ver), "error": None}
    except Exception as exc:
        return {"installed": False, "version": None, "error": f"{type(exc).__name__}: {exc}"}

for pkg in ["torch", "torchvision", "numpy", "shap_e", "clip", "trimesh", "fastapi", "uvicorn", "pydantic"]:
    info["packages"][pkg] = probe_pkg(pkg)

if info["packages"]["torch"]["installed"]:
    try:
        import torch
        info["cuda_available"] = bool(torch.cuda.is_available())
        if info["cuda_available"]:
            info["cuda_device"] = torch.cuda.get_device_name(0)
    except Exception:
        pass

print(json.dumps(info))
'@

$foundValidPython = $false
$foundCudaShapEEnv = $false

if ($candidatePaths.Count -eq 0) {
    Write-Output "  No valid Python executables detected."
    Add-CheckResult -Category "Python Installations" -Status "NOT INSTALLED" -Summary "No Python interpreter found"
} else {
    foreach ($pyExe in $candidatePaths) {
        try {
            $rawJson = $probeScript | & $pyExe - 2>$null
            if ($LASTEXITCODE -ne 0 -or -not $rawJson) {
                Write-Output ("  Skipped unusable Python executable: {0}" -f $pyExe)
                continue
            }
            $probe = ($rawJson -join "`n") | ConvertFrom-Json
            $foundValidPython = $true

            Write-Output ("  Interpreter    : {0} (Python {1})" -f $probe.executable, $probe.python)
            $pkgs = $probe.packages
            $torchDesc = if ($pkgs.torch.installed) { $pkgs.torch.version } else { "NOT INSTALLED" }
            $tvDesc    = if ($pkgs.torchvision.installed) { $pkgs.torchvision.version } else { "NOT INSTALLED" }
            $npDesc    = if ($pkgs.numpy.installed) { $pkgs.numpy.version } else { "NOT INSTALLED" }
            $seDesc    = if ($pkgs.shap_e.installed) { "OK" } else { "NOT INSTALLED" }
            $clipDesc  = if ($pkgs.clip.installed) { "OK" } else { "NOT INSTALLED" }
            $triDesc   = if ($pkgs.trimesh.installed) { $pkgs.trimesh.version } else { "NOT INSTALLED" }
            $apiDesc   = if ($pkgs.fastapi.installed -and $pkgs.uvicorn.installed -and $pkgs.pydantic.installed) {
                "fastapi $($pkgs.fastapi.version), uvicorn $($pkgs.uvicorn.version), pydantic $($pkgs.pydantic.version)"
            } else {
                "MISSING (fastapi=$($pkgs.fastapi.installed), uvicorn=$($pkgs.uvicorn.installed), pydantic=$($pkgs.pydantic.installed))"
            }

            Write-Output ("    torch / tv   : {0} / {1} (CUDA={2}, Device={3})" -f $torchDesc, $tvDesc, $probe.cuda_available, ($probe.cuda_device -as [string]))
            Write-Output ("    numpy        : {0}" -f $npDesc)
            Write-Output ("    shap_e / clip: {0} / {1}" -f $seDesc, $clipDesc)
            Write-Output ("    trimesh      : {0}" -f $triDesc)
            Write-Output ("    web stack    : {0}" -f $apiDesc)

            if ($pkgs.torch.installed -and $probe.cuda_available -and $pkgs.shap_e.installed -and $pkgs.clip.installed -and $pkgs.trimesh.installed -and $pkgs.fastapi.installed -and $pkgs.uvicorn.installed -and $pkgs.pydantic.installed) {
                $foundCudaShapEEnv = $true
                Add-CheckResult -Category ("Python {0} Env" -f $probe.python) -Status "PASS" -Summary ("{0} has CUDA ({1}), torch {2}, shap_e, clip, trimesh, fastapi/uvicorn/pydantic" -f $probe.executable, $probe.cuda_device, $torchDesc)
            } elseif ($pkgs.shap_e.installed -and $pkgs.torch.installed -and -not $probe.cuda_available) {
                Add-CheckResult -Category ("Python {0} Env" -f $probe.python) -Status "BLOCKED" -Summary ("{0} has shap_e + torch {1} but CUDA is unavailable (torch.cuda.is_available() == False)" -f $probe.executable, $torchDesc)
            } elseif ($pkgs.torch.installed -and $probe.cuda_available -and $pkgs.shap_e.installed -and $pkgs.clip.installed) {
                Add-CheckResult -Category ("Python {0} Env" -f $probe.python) -Status "BLOCKED" -Summary ("{0} has CUDA+Shap-E+CLIP, but missing backend/mesh runtime (trimesh={1}, fastapi={2}, uvicorn={3}, pydantic={4})" -f $probe.executable, $pkgs.trimesh.installed, $pkgs.fastapi.installed, $pkgs.uvicorn.installed, $pkgs.pydantic.installed)
            } else {
                Add-CheckResult -Category ("Python {0} Env" -f $probe.python) -Status "NOT INSTALLED" -Summary ("{0} lacks neural runtime (torch={1}, cuda={2}, shap_e={3}, clip={4})" -f $probe.executable, $pkgs.torch.installed, $probe.cuda_available, $pkgs.shap_e.installed, $pkgs.clip.installed)
            }
        } catch {
            Write-Output ("  Error probing {0}: {1}" -f $pyExe, $_.Exception.Message)
        }
    }

    if (-not $foundValidPython) {
        Add-CheckResult -Category "Python Installations" -Status "NOT INSTALLED" -Summary "No usable Python interpreter responded"
    } elseif (-not $foundCudaShapEEnv) {
        Add-CheckResult -Category "Neural Python Stack" -Status "BLOCKED" -Summary "No discovered Python environment has CUDA PyTorch + Shap-E + CLIP + Trimesh + FastAPI together"
    }
}

# ---------------------------------------------------------------------------
# 6. Shap-E Checkpoint Cache & Active Environment Variables
# ---------------------------------------------------------------------------
Write-SectionHeader "6. Shap-E Cache and Configuration"
Write-Output ("  Resolved Cache Dir        : {0}" -f $resolvedCacheDir)
Write-Output ("  POLYGEN_PIPELINE_ADAPTER  : {0}" -f $(if ($env:POLYGEN_PIPELINE_ADAPTER) { $env:POLYGEN_PIPELINE_ADAPTER } else { "<unset> (default: none)" }))
Write-Output ("  POLYGEN_SHAP_E_DEVICE     : {0}" -f $(if ($env:POLYGEN_SHAP_E_DEVICE) { $env:POLYGEN_SHAP_E_DEVICE } else { "<unset> (default: auto)" }))
Write-Output ("  POLYGEN_SHAP_E_STEPS      : {0}" -f $(if ($env:POLYGEN_SHAP_E_STEPS) { $env:POLYGEN_SHAP_E_STEPS } else { "<unset> (default: 64)" }))
Write-Output ("  POLYGEN_SHAP_E_GUIDANCE_SCALE : {0}" -f $(if ($env:POLYGEN_SHAP_E_GUIDANCE_SCALE) { $env:POLYGEN_SHAP_E_GUIDANCE_SCALE } else { "<unset> (default: 15.0)" }))
Write-Output ("  POLYGEN_SHAP_E_AUTO_UNLOAD: {0}" -f $(if ($env:POLYGEN_SHAP_E_AUTO_UNLOAD) { $env:POLYGEN_SHAP_E_AUTO_UNLOAD } else { "<unset> (default: false)" }))
Write-Output ("  SHAP_E_CACHE_DIR          : {0}" -f $(if ($env:SHAP_E_CACHE_DIR) { $env:SHAP_E_CACHE_DIR } else { "<unset> (default: ~/.cache/shap_e)" }))

$requiredCacheFiles = @(
    "transmitter.pt",
    "text_cond.pt",
    "ViT-L-14.pt",
    "transmitter_config.yaml",
    "text_cond_config.yaml",
    "diffusion_config.yaml"
)

if (-not (Test-Path -LiteralPath $resolvedCacheDir -PathType Container)) {
    Write-Output "  Cache directory does not exist."
    Add-CheckResult -Category "Shap-E Cache" -Status "BLOCKED" -Summary ("Cache directory missing at {0}; weights/configs not provisioned" -f $resolvedCacheDir)
} else {
    $missingOrEmpty = New-Object System.Collections.Generic.List[string]
    foreach ($fileName in $requiredCacheFiles) {
        $filePath = Join-Path $resolvedCacheDir $fileName
        if (Test-Path -LiteralPath $filePath -PathType Leaf) {
            try {
                $item = Get-Item -LiteralPath $filePath -ErrorAction Stop
                $stream = [System.IO.File]::OpenRead($filePath)
                $stream.Close()
                if ($item.Length -gt 0) {
                    $sizeMB = [math]::Round($item.Length / 1MB, 2)
                    Write-Output ("  [OK] {0,-24} {1,12} bytes ({2} MB)" -f $fileName, $item.Length, $sizeMB)
                } else {
                    Write-Output ("  [EMPTY] {0}" -f $fileName)
                    $missingOrEmpty.Add("$fileName (empty)")
                }
            } catch {
                Write-Output ("  [UNREADABLE] {0}: {1}" -f $fileName, $_.Exception.Message)
                $missingOrEmpty.Add("$fileName (unreadable)")
            }
        } else {
            Write-Output ("  [MISSING] {0}" -f $fileName)
            $missingOrEmpty.Add($fileName)
        }
    }

    if ($missingOrEmpty.Count -eq 0) {
        Add-CheckResult -Category "Shap-E Cache" -Status "PASS" -Summary ("All 6 checkpoint/config files present and readable in {0}" -f $resolvedCacheDir)
    } else {
        Add-CheckResult -Category "Shap-E Cache" -Status "BLOCKED" -Summary ("Missing/unreadable cache files in {0}: {1}" -f $resolvedCacheDir, ($missingOrEmpty -join ", "))
    }
}

# ---------------------------------------------------------------------------
# 7. Summary
# ---------------------------------------------------------------------------
Write-SectionHeader "7. Readiness Summary"
$blockedCount = @($script:CheckResults | Where-Object { $_.Status -eq "BLOCKED" }).Count
$notInstCount = @($script:CheckResults | Where-Object { $_.Status -eq "NOT INSTALLED" }).Count
$passCount    = @($script:CheckResults | Where-Object { $_.Status -eq "PASS" }).Count

Write-Output ("  Counts -> PASS: {0} | BLOCKED: {1} | NOT INSTALLED: {2}" -f $passCount, $blockedCount, $notInstCount)
Write-Output "  Important: Static hardware/environment checks cannot guarantee end-to-end"
Write-Output "  inference stability or latency; integrated live neural inference still requires"
Write-Output "  controlled empirical verification on the target machine."

if ($blockedCount -gt 0) {
    Write-Output "  Overall Diagnostic Status: BLOCKED (resolve BLOCKED checks above before live inference)."
    exit 2
}

Write-Output "  Overall Diagnostic Status: CHECKS PASSED (static prerequisites look present; empirical inference verification still required)."
exit 0
