# Generates a spoken test question locally with Windows' built-in speech engine (no cloud).
param(
  [string]$Text = "When are the hubs back in stock?",
  [string]$Out = (Join-Path (Split-Path $PSScriptRoot -Parent) ".logs\test_question.wav")
)
Add-Type -AssemblyName System.Speech
New-Item -ItemType Directory -Force (Split-Path $Out) | Out-Null
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SetOutputToWaveFile($Out)
$s.Speak($Text)
$s.Dispose()
Write-Output $Out
