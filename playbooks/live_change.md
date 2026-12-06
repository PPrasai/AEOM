# Playbook: changes near live services

Every project in a workspace shares one live estate with the projects before it. That estate includes:

- a server and its web server config;
- a shared database server;
- DNS zones and deploy pipelines;
- processes the owner keeps running on their PC.

A change made for one project must never harm another project's live service. This playbook and `scripts/live_guard.py` carry that rule. Hook rule 9 enforces it.

## The register

`<workspace>/live-estate.json` is private. It stays outside every repository, because the methodology repo is public. It lists:

- the hosts;
- every live service, with its expected status;
- the shared resources and which projects use each one;
- the repositories whose pushes deploy;
- the commands that deploy;
- the local processes to leave alone.

The shape is in `templates/live-estate.example.json`. Only the owner changes the register, or an agent inside an owner window.

## At session start

Run `python aeom/scripts/live_guard.py status`. It lists what is live and what is shared. Treat everything in it as someone else's production. A new project picks its port, database and DNS names from what is still free there. It never reuses another project's.

## The rule

An agent never changes anything live by itself. The hook refuses a shell command that `live_guard.py classify` calls a live change:

- a write over ssh to a live host, or an interactive shell there;
- an upload outside `/tmp`;
- a GitHub secret, variable, workflow run or merge on a live repository;
- a push to a branch that deploys;
- stopping a protected process;
- a named deploy command.

Reads stay free: logs, `docker ps`, reading a config. So does staging files under `/tmp` on the server.

## When a change to something live is needed

1. Prepare it fully offline. Validate the new config with the server's own binary, the same version, in a container. Keep the exact commands and a restore command next to them.
2. Run `live_guard.py snapshot`. It records every service's status and certificate as they are now.
3. Hand it to the owner. Either they run the commands in their own terminal, or they open a window for you with `python aeom/scripts/live_guard.py allow --minutes 30 --reason "<change>"`, run in their own terminal. An agent can never open the window.
4. Right after the change, run `live_guard.py check`.
   - Any service that was healthy and is not now is a regression. Restore at once with the restore command, stop, and tell the owner.
   - Never "fix forward" on a shared resource while another project is down.
5. When the change adds a service or changes what one should answer, propose the register update to the owner.

## Shared resources: rules that held

- **Web server config.** A site block or global option for one project can capture another's hosts. Read `knowledge/gotchas/caddy.md`.
- **Database.** Create only your project's own database and role. Never DROP, ALTER or GRANT on another project's.
- **Ports and networks.** Take the next free port from the register. Never rebind one in use.
- **DNS.** Change only the records your project owns. A zone shared by several projects is changed by the owner.
