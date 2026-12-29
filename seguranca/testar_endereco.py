"""Qual forma de escrever o endereço na regra pega a escrita no registrador 4? Relê a captura do teste, uma regra por forma.

A captura tem duas escritas do intruso: registrador 4 (estado) e registradores 0 e 1 (velocidade).

    python seguranca/testar_endereco.py
"""
import json, subprocess, tempfile
from pathlib import Path

AQUI = Path(__file__).parent
FORMAS = ["address 1", "address 2", "address 3", "address 4", "address 5", "address 6", "address >3", "address >4", "address 4<>6",
          "address 4, value 0", "address 5, value 0"]


def medir(captura=AQUI / "captura.pcap"):
    with tempfile.TemporaryDirectory() as d:
        regras = Path(d) / "formas.rules"
        regras.write_text("".join(
            f'alert modbus any any -> any any (msg:"{f}"; modbus: access write holding, {f}; sid:{i}; rev:1;)\n'
            for i, f in enumerate(FORMAS, 1)))
        r = subprocess.run(["suricata", "-c", AQUI / "suricata.yaml", "-S", regras, "-r", captura, "-l", d, "-k", "none"],
                           capture_output=True, text=True)
        if r.returncode or "error" in (r.stdout + r.stderr).lower():
            print(r.stdout + r.stderr)
        n = dict.fromkeys(FORMAS, 0)
        for linha in (Path(d) / "eve.json").read_text().splitlines():
            e = json.loads(linha)
            if e["event_type"] == "alert":
                n[e["alert"]["signature"]] += 1
        return n


if __name__ == "__main__":
    for forma, n in medir().items():
        print(f"{forma:22} {n} alerta(s)")
