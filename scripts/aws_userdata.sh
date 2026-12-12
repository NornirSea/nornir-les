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
apt-get update -qq
apt-get install -y -qq gfortran g++ make cmake coreutils libopenmpi-dev openmpi-bin libnetcdff-dev netcdf-bin \
  libfftw3-dev python3-pip python3-venv flex bison git unzip curl python3-numpy python3-scipy python3-netcdf4 python3-matplotlib
if ! command -v aws >/dev/null; then
  curl -fsSL https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip -o /tmp/awscli.zip && unzip -q /tmp/awscli.zip -d /tmp && /tmp/aws/install
fi
sudo -u ubuntu -H git clone --depth 1 --branch "$REF" https://github.com/NornirSea/nornir-les.git /home/ubuntu/nornir-les
sudo -u ubuntu -H bash /home/ubuntu/nornir-les/scripts/aws_run.sh "$B" "$K" "$LIMIT"
