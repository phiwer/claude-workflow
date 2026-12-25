# Project rules

## Git

- [GIT-1] Read a branch name from its full ref (`git symbolic-ref HEAD`, `%(refname:lstrip=2)`), never with
  `--short` or `%(refname:short)`, which print `heads/<name>` when a tag has the same name. (WF-23)
- [GIT-2] When factory code switches a developer's checkout, use `git switch --no-overwrite-ignore`: a plain
  `git switch` silently replaces an ignored file, such as `.env`, that the target branch tracks. (WF-35)
