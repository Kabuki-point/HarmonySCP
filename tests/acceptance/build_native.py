"""Build host test binaries from the selected product commit and an existing libssh2 build."""
import argparse,os,subprocess
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--libssh2-source',type=Path,required=True);p.add_argument('--libssh2-build',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
cpp=a.source/'entry/src/main/cpp';a.output.parent.mkdir(parents=True,exist_ok=True)
args=[os.environ.get('CXX','c++'),'-std=c++17','-pthread','-I'+str(cpp),'-I'+str(a.libssh2_source/'include'),str(Path(__file__).with_name('openssh_application.cpp'))]
args += [str(cpp/name) for name in ['ssh_client.cpp','sftp_transfer.cpp','terminal_session.cpp','ops_exec.cpp']]
args += [str(a.libssh2_build/'src/libssh2.a'),'-lcrypto','-lz','-o',str(a.output)]
subprocess.run(args,check=True)
