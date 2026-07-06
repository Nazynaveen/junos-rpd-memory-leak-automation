import telnetlib
import time
import os
import subprocess
from datetime import datetime


ROUTER_USER = "regress"
ROUTER_PASS = "MaRtInI"

router_name = "jwhisky"
wait_minutes = 1

#LOG_FILE = get_next_logfile()

def get_next_logfile(base_name="router_session", ext=".log"):
    i = 1
    while True:
        file_name = f"{base_name}_{i}{ext}"
        if not os.path.exists(file_name):
            return file_name
        i += 1


LOG_FILE = get_next_logfile()


def log_write(text):
    with open(LOG_FILE, "a") as f:
        f.write(text + "\n")


def recv_until(tn, prompts, timeout=30):

    buff = ""
    start = time.time()

    while time.time() - start < timeout:

        try:
            data = tn.read_very_eager().decode(errors="ignore")
        except EOFError:
            return buff

        if data:
            buff += data

            for p in prompts:
                if p in buff:
                    return buff

        time.sleep(0.2)

    return buff


def send_cmd(tn, cmd, prompts=[">", "#"], timeout=40):

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    log_write(f"\n[{timestamp}] COMMAND: {cmd}")
    print(f"\nRunning: {cmd}")

    try:
        tn.write(cmd.encode() + b"\n")
        output = recv_until(tn, prompts, timeout)
#b"hello"Same text, but in machine-readable format
    except EOFError:
        print("Connection closed by router")
        log_write("Connection closed by router")
        return ""

    print(output, end="")
    log_write(output)

    return output


def baseline_commit(tn):

    send_cmd(tn, "configure", ["#"])

    send_cmd(
        tn,
        "load update /var/tmp/baseline-config.conf",
        ["load complete", "#"],
        60
    )
    #"load complete" OR #
    send_cmd(
        tn,
        "commit synchronize",
        ["commit complete", "#"],
        120
    )

    send_cmd(tn, "exit", [">"])


def rollback_commit(tn):

    send_cmd(tn, "configure", ["#"])

    send_cmd(tn, "rollback 1", ["load complete", "#"], 40)

    send_cmd(tn, "commit synchronize", ["commit complete", "#"], 120)

    send_cmd(tn, "exit", [">"])


def get_cmds(tn):

    show_cmds = [

        "show route summary | no-more",
        "show krt state | no-more",
        "show task memory detail | no-more",
        "show task memory cached | no-more",
        "show interface routing | no-more",
        "show interface terse | no-more",
        "show routing nhdb summary | no-more",
        "show krt next-hop | no-more",
        "show task objects reference | no-more",
        "show krt queue | no-more",
        "show krt async queue | no-more",
        "show task jobs | no-more",
        "show route instance summary | no-more",
        "show interfaces terse routing-instance all | no-more",
        "show task memory leak | no-more",
        "show task memory leak | display json | no-more",
        "show task memory detail | display json | no-more",

    ]

    for cmd in show_cmds:
        send_cmd(tn, cmd, [">", "#"], 60)



def run_memleak():

    log_write("\n========== MEMLEAK Testing START ==========\n")

    print(f"Connecting to router {router_name}...\n")

    tn = telnetlib.Telnet(router_name)

    tn.read_until(b"login:")
    tn.write(ROUTER_USER.encode() + b"\n")

    tn.read_until(b"Password:")
    tn.write(ROUTER_PASS.encode() + b"\n")

    login_output = recv_until(tn, ["%"])
    log_write(login_output)

    send_cmd(tn, "cli", [">"])
    send_cmd(tn, "set cli timestamp")

    print(f"Waiting {wait_minutes} minutes...")
    time.sleep(wait_minutes * 60)

    # ROUND 1
    baseline_commit(tn)
    #time.sleep((wait_minutes - 15) * 60)
    get_cmds(tn)

    send_cmd(
        tn,
        "show task memory leak | append /var/log/task_memory_Leak_1.txt"
    )


    print("Round 1 completed")

    # ROUND 2
    send_cmd(tn, "set task memory-leak-detector on")


    rollback_commit(tn)

    time.sleep(wait_minutes * 60)

    baseline_commit(tn)

    #time.sleep((wait_minutes - 15) * 60)

    get_cmds(tn)

    send_cmd(
        tn,
        "show task memory leak | append /var/log/task_memory_Leak_2.txt"
    )

    print("Round 2 completed")

    # ROUND 3
    send_cmd(tn, "set task mem-alloc-free-trace leaks block on")

    send_cmd(tn, "set task mem-alloc-free-trace leaks cookie on")


    rollback_commit(tn)

    time.sleep(wait_minutes * 60)

    baseline_commit(tn)

    #time.sleep((wait_minutes - 15) * 60)

    get_cmds(tn)

    send_cmd(
        tn,
        "show task memory leak | append /var/log/task_memory_Leak_3.txt"
    )
    print("Round 3 completed")

    send_cmd(
        tn,
        "request system core-dump routing running",
        [">", "#"],
        120
    )

    send_cmd(tn, "set task memory-leak-detector off")
    send_cmd(tn, "set task mem-alloc-free-trace leaks block off")
    send_cmd(tn, "set task mem-alloc-free-trace leaks cookie off")

    send_cmd(tn, "exit")
    send_cmd(tn, "exit")

    #tn.close()

    print("Round 3 completed")
    print("\nSwitching to Linux shell for FTP upload")

    # 1) change directory in Linux
    fusion_path = "/volume/jaas-scratch/compiler-tools-team/sanitizer/jsanitizers/pre-post-scripts/fusion_module"
    if not os.path.isdir(fusion_path):
       print("Path not found:", fusion_path)
       exit()

    os.chdir(fusion_path)

    print("Changed directory to:", fusion_path)

    # FTP details
    ftp_user = "regress"
    ftp_pass = "MaRtInI"
    local_file = "generate-app-build-txt.sh"
    remote_dir = "/var/tmp"

    # 2) run ftp
    ftp_commands = f"""
    user {ftp_user} {ftp_pass}
    binary
    cd {remote_dir}
    put {local_file}
    bye
    """

    result = subprocess.run(
    ["ftp", "-inv", router_name],
    input=ftp_commands,
    text=True,
    capture_output=True
    )

    print("\nFTP upload completed")
    os.chdir("/volume/regression01/MX-RCT/naveen")


    log_write("===== FTP OUTPUT =====")
    log_write(result.stdout)

    # generating rpd live_core

    log_write("\n========== Generate RPD live core ==========\n")

    print(f"Connecting to router {router_name}...\n")

    tn = telnetlib.Telnet(router_name)

    tn.read_until(b"login:")
    tn.write(ROUTER_USER.encode() + b"\n")

    tn.read_until(b"Password:")
    tn.write(ROUTER_PASS.encode() + b"\n")

    login_output = recv_until(tn, ["%"])
    log_write(login_output)

    send_cmd(tn, "cd /var/tmp", ["%"])
    send_cmd(tn, "sh /var/tmp/generate-app-build-txt.sh /usr/libexec64/rpd", ["%"])
    tn.close()

    print("RPD live core generated succesfully")
    print("Logs saved to:", LOG_FILE)


if __name__ == "__main__":
    run_memleak()
