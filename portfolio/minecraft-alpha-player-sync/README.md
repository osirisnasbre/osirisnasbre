[Portfolio](https://github.com/osirisnasbre)  /  [Minecraft](https://github.com/users/osirisnasbre/projects/8)

# Minecraft Alpha Player Sync

**Technology** · Python, Linux and the NBT save format

## Overview

Can a player switch between two identities in the same Minecraft Alpha world and pick up exactly where they left off? The experiment carries the complete player save across the switch, including inventory, health and position.

## Design challenge

A player can leave while the game is still writing progress. The prototype waits for a stable save and keeps a backup before transferring it. If the result is uncertain, it pauses the next session. Synthetic tests exercise the handoff without requiring a real world or player account.

## Why there is no download

The prototype was designed for disposable test saves. Its simulated tests give limited assurance about how it would handle irreplaceable game progress.

---

**Project showcase** · This page contains only the project description. The source and release files are private.
