@echo off
title FootScope Lab installer
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
