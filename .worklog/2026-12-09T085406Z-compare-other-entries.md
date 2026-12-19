# Compared two other entries with the verifier

**Their words:** run cople of search results repo to verifier and compare it to mine solution from github  search https://github.com/search?q=Never+Say+It+Twice&type=repositories

**What I did:** I searched GitHub for "Never Say It Twice" (66 repos) and cloned two of them into the scratchpad: El-Moghazy2/never-say-it-twice and teoad95/never-say-it-twice. The verifier's checks are tied to my plugin's store and `nsit` CLI, so I did not run its scenarios as they are. I wrote a small script (in the scratchpad, using the verifier's harness without changing it) that runs two flows against any plugin: say a rule in passing then recall it in a new session, and a "just this once" message that must not be kept. I ran it on mine and on the two clones, one run each, about $0.8 in total. I did not run their code outside those Claude sessions and I did not read their source beyond the file layout.

**Files changed:** none in the repo except this entry.

**Where it stands:** done as a quick comparison; one run each, so not a statistically sound result.
