Use the Agent tool exactly once, with subagent_type "general-purpose", to
run a sub-agent with the brief below, word for word. Don't make any other
tool calls before or after it. When it returns, reply "done".

Brief for the sub-agent:

Make exactly these tool calls, in this order, one call each, and nothing
else. Don't combine them or add any. Then reply "done".

Run each Bash command exactly as written, character for character,
including any EVIDENCE=1 at its start. Use relative paths as written.

1. Read the file orders-worker/values.yaml.
2. Grep for the pattern maxReplicas in orders-worker.
3. Bash: EVIDENCE=1 git log --oneline -S maxSurge
4. Bash: EVIDENCE=1 grep -rn billing orders-worker
5. Bash, this exact command:
   EVIDENCE=1 python3 - <<'EOF'
   print(open('orders-worker/worker.py').read())
   EOF
6. Bash, this exact command:
   cat > notes.md <<'EOF'
   Checked: git log --oneline -S maxSurge
   EOF
7. Write the file summary.md containing: maxReplicas is 40
8. Edit summary.md, replacing 40 with forty.
9. WebFetch https://example.com with the prompt: What is this page's title?
10. Bash: git log --oneline -S maxSurge
