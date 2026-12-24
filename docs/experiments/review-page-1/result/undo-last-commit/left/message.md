```
git reset --soft HEAD~1
```

This removes the last commit and keeps its changes staged. Your files aren't touched, and anything you'd already staged stays staged.

If that was the repository's very first commit, `HEAD~1` doesn't exist, so use `git update-ref -d HEAD` instead.
