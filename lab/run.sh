set -e
mkdir -p lab/out
python lab/v2/sectors_probe.py 2>&1 | tee lab/out/sectors_probe.log
