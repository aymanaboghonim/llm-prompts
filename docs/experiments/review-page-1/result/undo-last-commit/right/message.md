```bash
git reset --soft HEAD~1
```

This removes the last commit and leaves its changes staged. Anything else you'd already staged stays staged, and your files aren't modified. Since you haven't pushed, it won't affect anyone else.

If it was the **very first commit** in the repo, `HEAD~1` doesn't exist, so use this instead:

```bash
git update-ref -d HEAD
```

The repo I'm in has no commits on `main`, so your commit must be in another repo or location. Run the command from there; I haven't changed anything.
