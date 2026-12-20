# Working in Mycelia

Follow the [Open Project handbook](https://github.com/jasonelias144-svg/policy-handbook). Read its orientation, this repository's STATUS.md and the open pull requests at the start of a session. The founder decides the project's purpose and who works on it; the technical lead decides about the code and records a P4 verdict on every pull request before it merges.

- Use a branch and a pull request for every change. Update STATUS.md. Push the branch before leaving. Record attribution in the PR and in commit trailers of the form `Made-by: Name (AI)` or `Made-by: Name (human)`.
- Before marking a change ready, run `python3 tools/check_known_failures.py`. A repair takes its tests off `known-failures.txt` in the same change; never add a test to the list to make CI pass without saying why in the pull request.
- Keep DeepSeek's code distinguishable from later work. A change to a Brick says in its commit what it changed and why. The original text stays in the conversation record (README.md, "Where this came from").
- No keys, personal data or private records in the repository.
- Write plainly. Use "they" for an AI agent. Report what ran and the limits of its evidence.
- Merge method: squash.
