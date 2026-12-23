# Project rules

## Git

- [GIT-1] Read a branch name from its full ref (`git symbolic-ref HEAD`, `%(refname:lstrip=2)`), never with
  `--short` or `%(refname:short)`, which print `heads/<name>` when a tag has the same name. (WF-23)
