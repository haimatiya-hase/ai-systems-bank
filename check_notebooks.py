"""Execute the read-only demonstration cells in isolated Jupyter kernels."""

from jupyter_client import KernelManager
import os, json
from pathlib import Path


def run(path):
    manager = KernelManager(kernel_name="python3")
    manager.start_kernel()
    c = manager.client()
    c.start_channels()
    results = []
    try:
        c.wait_for_ready(timeout=50)
        for i, cell in enumerate(json.loads(path.read_text())["cells"]):
            if cell["cell_type"] != "code":
                continue
            mid = c.execute("".join(cell["source"]))
            while True:
                msg = c.get_iopub_msg(timeout=150)
                if msg["parent_header"].get("msg_id") != mid:
                    continue
                if msg["msg_type"] == "error":
                    raise RuntimeError(
                        msg["content"]["ename"], msg["content"]["evalue"][:160]
                    )
                if (
                    msg["msg_type"] == "status"
                    and msg["content"]["execution_state"] == "idle"
                ):
                    break
            results.append(i)
    finally:
        c.stop_channels()
        manager.shutdown_kernel(now=True)
    return results


if __name__ == "__main__":
    out = {str(p): run(p) for p in sorted(Path(".").glob("0*.ipynb"))}
    Path("proof/notebooks.json").write_text(json.dumps(out, indent=2))
    print(out)
