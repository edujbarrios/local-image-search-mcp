# Claude Desktop Configuration Examples

This directory contains example configuration files for Claude Desktop on different platforms.

## macOS

Config file location: `~/Library/Application Support/Claude/claude_desktop_config.json`

## Windows

Config file location: `%APPDATA%\Claude\claude_desktop_config.json`

## Linux

Config file location: `~/.config/Claude/claude_desktop_config.json`

## Important Notes

1. **Use absolute paths** - relative paths won't work
2. **Replace USERNAME** with your actual username
3. **Replace paths** with your actual installation directory
4. **Restart Claude Desktop** completely after editing config
5. **Check logs** if server doesn't appear (see README.md troubleshooting section)

## Files in this directory

- `claude_desktop_config.macos.json` - Example for macOS
- `claude_desktop_config.windows.json` - Example for Windows
- `claude_desktop_config.linux.json` - Example for Linux
- `claude_desktop_config.advanced.json` - Advanced multi-instance setup
