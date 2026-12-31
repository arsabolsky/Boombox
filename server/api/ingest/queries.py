"""Which osquery queries each client runs.

Every client has its own list of queries in the database (the client_queries table).
GET /api/v1/poll/queries hands out the ones that are turned on. People change the list
on the dashboard (Clients page): turn queries on or off, edit them, remove them, or add
one from the catalog below or a custom one.

CATALOG is the list of ready-made queries for each OS. The ones marked add_on_register
are added to every new client, so it starts with sensible defaults. The rest are offered
in the dashboard's "Add query" menu.

To offer a new ready-made query, add it to CATALOG and restart the server.
Test it on a real machine first with:  osqueryi --json "<sql>"
"""

from schemas import Client, DefaultQuery, Query
from storage.query_history import record_query_poll
from storage.database import add_client_queries, clients_without_default_queries, get_client_queries

# The pipeline uses the rows of these two by name: triage/decision.py adds each process's
# parent and connections as context for Jev, and remediation/save.py groups an attack by
# process family. Turning them off still works, but Jev sees less and fixes are less precise.
PIPELINE_NOTE = " Boombox's AI uses this one for context, so leave it on."

PROCESSES = "SELECT pid, parent, name, path, cmdline, uid, on_disk FROM processes"
CONNECTIONS = (
    "SELECT s.pid, p.name AS process_name, s.remote_address, s.remote_port "
    "FROM process_open_sockets s LEFT JOIN processes p USING (pid) "
    "WHERE s.remote_address NOT IN ('', '0.0.0.0', '::', '127.0.0.1', '::1')"
)
LISTENING = (
    "SELECT l.pid, p.name AS process_name, l.port, l.address, l.protocol "
    "FROM listening_ports l LEFT JOIN processes p USING (pid) WHERE l.port != 0"
)

CATALOG: dict[str, list[DefaultQuery]] = {
    "linux": [
        DefaultQuery(name="processes", sql=PROCESSES, add_on_register=True,
                     description="Every running process with its parent and command line." + PIPELINE_NOTE),
        DefaultQuery(name="network_connections", sql=CONNECTIONS, add_on_register=True,
                     description="Outbound connections and the process behind each one." + PIPELINE_NOTE),
        DefaultQuery(name="cron_jobs", sql="SELECT command, path FROM crontab", add_on_register=True,
                     description="Scheduled cron jobs: a common way for malware to come back after a reboot."),
        DefaultQuery(name="admin_users", sql="SELECT uid, username, shell FROM users WHERE uid = 0",
                     add_on_register=True, description="Accounts with root's uid 0. There should only be root."),
        DefaultQuery(name="listening_ports", sql=LISTENING,
                     description="Ports this machine accepts connections on, and which process opened each."),
        DefaultQuery(name="logged_in_users", sql="SELECT user, host, time, pid FROM logged_in_users",
                     description="Who is logged in right now, and from where."),
        DefaultQuery(name="ssh_authorized_keys",
                     sql="SELECT u.username, k.key_file, k.algorithm FROM users u JOIN authorized_keys k USING (uid)",
                     description="SSH keys that can log in as each user: an added key is a quiet backdoor."),
        DefaultQuery(name="suid_binaries", sql="SELECT path, username, groupname, permissions FROM suid_bin",
                     description="Programs that run as their owner (often root). A new one can be a privilege escalation."),
        DefaultQuery(name="systemd_services",
                     sql="SELECT id, description, active_state, sub_state, fragment_path FROM systemd_units "
                         "WHERE active_state = 'active'",
                     description="Running systemd units, including services added to start at boot."),
        DefaultQuery(name="kernel_modules", sql="SELECT name, size, used_by, status FROM kernel_modules",
                     description="Loaded kernel modules: rootkits often load one."),
        DefaultQuery(name="temp_files",
                     sql="SELECT path, size, mtime FROM file "
                         "WHERE directory IN ('/tmp', '/var/tmp', '/dev/shm') AND type = 'regular'",
                     description="Files in /tmp, /var/tmp and /dev/shm, where droppers and miners like to hide."),
        DefaultQuery(name="hosts_file", sql="SELECT address, hostnames FROM etc_hosts",
                     description="Entries in /etc/hosts, which can redirect names to an attacker's address."),
    ],
    "windows": [
        DefaultQuery(name="processes", sql="SELECT pid, parent, name, path, cmdline, on_disk FROM processes",
                     add_on_register=True,
                     description="Every running process with its parent and command line." + PIPELINE_NOTE),
        DefaultQuery(name="network_connections", sql=CONNECTIONS, add_on_register=True,
                     description="Outbound connections and the process behind each one." + PIPELINE_NOTE),
        DefaultQuery(name="scheduled_tasks",
                     sql="SELECT name, action, path, enabled FROM scheduled_tasks WHERE enabled = 1",
                     add_on_register=True,
                     description="Enabled scheduled tasks: a common way for malware to come back after a reboot."),
        DefaultQuery(name="startup_programs", sql="SELECT name, path, source FROM autoexec", add_on_register=True,
                     description="Everything set to start automatically: Run keys, startup folders, services."),
        DefaultQuery(name="listening_ports", sql=LISTENING,
                     description="Ports this machine accepts connections on, and which process opened each."),
        DefaultQuery(name="logged_in_users", sql="SELECT user, host, time, pid FROM logged_in_users",
                     description="Who is logged in right now, and from where."),
        DefaultQuery(name="services",
                     sql="SELECT name, display_name, status, start_type, path, user_account FROM services",
                     description="Installed services and the program each one runs."),
        DefaultQuery(name="local_admins",
                     sql="SELECT u.username, g.groupname FROM user_groups ug "
                         "JOIN users u USING (uid) JOIN groups g USING (gid) WHERE g.groupname = 'Administrators'",
                     description="Members of the local Administrators group."),
        DefaultQuery(name="security_products", sql="SELECT type, name, state, signatures_up_to_date "
                                                    "FROM windows_security_products",
                     description="Antivirus and firewall status, e.g. Defender turned off."),
        DefaultQuery(name="temp_files",
                     sql="SELECT path, size, mtime FROM file WHERE directory = 'C:\\Windows\\Temp' AND type = 'regular'",
                     description="Files in C:\\Windows\\Temp, where droppers like to hide."),
    ],
}


def catalog_for(os_name: str) -> list[DefaultQuery]:
    return CATALOG.get(os_name.lower(), [])


def config_for(query: DefaultQuery) -> dict:
    """How a catalog query is stored in client_queries.query_configuration."""
    return {"query": query.sql, "source": "default"}


def add_default_queries(client_id: str, os_name: str) -> int:
    """Give a client the catalog queries marked add_on_register. Skips names it already has."""
    defaults = [q for q in catalog_for(os_name) if q.add_on_register]
    return add_client_queries(client_id, [(q.name, config_for(q)) for q in defaults])


def add_missing_default_queries():
    """Once per client: give clients that never got default queries (registered before
    queries moved into the database) their defaults. Runs when the server starts."""
    for client_id, os_name in clients_without_default_queries():
        added = add_default_queries(client_id, os_name or "")
        print(f"[queries] gave client {client_id} its {added} default queries")


def queries_for(client: Client) -> list[Query]:
    """This client's queries that are turned on, for GET /api/v1/poll/queries."""
    queries = [row for row in get_client_queries(client.client_id) if row["query_configuration"].get("query")]
    record_query_poll(client.client_id, queries)
    return [Query(name=row["query_name"], sql=row["query_configuration"]["query"]) for row in queries]
