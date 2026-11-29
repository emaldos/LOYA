# LOYA Commands AI Template

## 1. Prompt For AI
Rewrite the user's command list into LOYA Commands Notes markdown.
Return only the import content from section 2.
Each command must be under a level 2 heading.
Use Category, Sub Category, Tags, and Description metadata when available.
When there are several commands on one subject, give them all the same Category and sort them with Sub Category.
Put the command body inside one fenced code block.
Write braces that are code as {!word} (jq '{!name}'): LOYA sends {word} and fills nothing. JSON and ${...} need nothing.
Do not add explanations outside the format.

## 2. Exact Import Format
````markdown
# Commands Notes

## Example Command
- Category: General
- Sub Category: Shell
- Tags: demo
- Description: Example command

```bash
echo hello
```
````
