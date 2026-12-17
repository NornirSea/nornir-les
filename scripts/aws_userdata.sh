#!/bin/bash
# User data for an LES run machine (filled in and sent by les_aws.yml). Runs as root at first boot.
# Whatever happens, the machine powers off at the end (it is started with shutdown behaviour 'terminate',
# so powering off deletes it), and a hard limit powers it off even if something hangs.
exec > /var/log/nornir-run.log 2>&1
set -x
B="__BUCKET__"; K="__KEY__"; LIMIT=__LIMIT__; REF="__REF__"
shutdown -h +$(( 2 * LIMIT / 60 + 90 ))        # dead-man switch: two PALM stages at most + 90 min for setup and results
up() { aws s3 cp /var/log/nornir-run.log "s3://$B/runs/$K/logs/machine.log" --only-show-errors || true; }
trap 'up; shutdown -h now' EXIT
export DEBIAN_FRONTEND=noninteractive
# downloads at first boot sometimes fail (a mirror or the network not ready yet): retry each step a few times
retry() { local i; for i in 1 2 3 4 5; do "$@" && return 0; sleep $(( i * 20 )); done; return 1; }
retry apt-get update -qq
retry apt-get install -y -qq gfortran g++ make cmake coreutils libopenmpi-dev openmpi-bin libnetcdff-dev netcdf-bin \
  libfftw3-dev python3-pip python3-venv flex bison git unzip curl python3-numpy python3-scipy python3-netcdf4 python3-matplotlib
getaws() { curl -fsSL https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip -o /tmp/awscli.zip && rm -rf /tmp/aws &&
           unzip -q /tmp/awscli.zip -d /tmp && /tmp/aws/install --update; }
command -v aws >/dev/null || retry getaws || retry snap install aws-cli --classic || true
command -v aws >/dev/null || { echo "no AWS command line tools: cannot report or fetch inputs"; exit 1; }
aws s3 cp /var/log/nornir-run.log "s3://$B/runs/$K/logs/machine.log" --only-show-errors || true   # first sign of life
clone() { rm -rf /home/ubuntu/nornir-les; sudo -u ubuntu -H git clone --depth 1 --branch "$REF" https://github.com/NornirSea/nornir-les.git /home/ubuntu/nornir-les; }
retry clone
sudo -u ubuntu -H bash /home/ubuntu/nornir-les/scripts/aws_run.sh "$B" "$K" "$LIMIT"
