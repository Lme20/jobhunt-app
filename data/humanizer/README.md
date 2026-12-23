# Humanizer guides

Used by `humanize.py` for the second pass on each cover letter.

- `en.md`: `SKILL.md` from [blader/humanizer](https://github.com/blader/humanizer)
  (v4.0.0, commit a32f244), MIT license in `LICENSE`. Used for English letters.
- Swedish letters use the `humanizer-svenska` skill from
  [nordefors-max/claude-humanizer-svenska](https://github.com/nordefors-max/claude-humanizer-svenska),
  read from `~/.claude/skills/humanizer-svenska/SKILL.md`. That repository has no license, so
  it is not copied here. Without it installed, Swedish letters use `en.md` and your Swedish
  rules from `data/instructions.md`.

To update `en.md`, copy the newer `SKILL.md` over it and update the version above.
