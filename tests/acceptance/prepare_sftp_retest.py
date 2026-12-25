"""Prepare a fresh GUI snapshot with the supported cleanup patch and optional export probe.

No Git refs, index, original source files, signing or global SDK configuration are changed.
"""
import argparse,hashlib,io,json,shutil,subprocess,tarfile
from pathlib import Path

OWNER_BLOCK='''        const UploadOwner owner{host, port, Status().fingerprint, user};
        if (!RecoverUploads(session, fd, [&]() { return cancelled_.load(); }, owner, abandonedUploads_)) {
            throw std::runtime_error("清理中断上传时连接断开，请重新连接");
        }
        if (cancelled_) throw std::runtime_error("cancelled");
'''
PENDING_BLOCK='''                if (!outcome.abandonedUpload.empty()) {
                    // Bound retained paths even if a server permanently denies removal.
                    if (abandonedUploads_.size() == 64) abandonedUploads_.erase(abandonedUploads_.begin());
                    abandonedUploads_.push_back({owner, std::move(outcome.abandonedUpload), outcome.uploadLimit});
                }
'''

def prepare(source,fix_source,output,ref,bundle,diagnostic=False):
    if output.exists():raise ValueError('Output must be a fresh directory')
    if not bundle.startswith('com.example.har_scp.'):raise ValueError('Isolated bundle required')
    current=fix_source/'entry/src/main/cpp'
    fix_cpp=(current/'ssh_client.cpp').read_text()
    if OWNER_BLOCK not in fix_cpp or PENDING_BLOCK not in fix_cpp:
        raise ValueError('Unsupported cleanup patch shape; inspect and adapt explicitly')
    data=subprocess.check_output(['git','archive',ref],cwd=source)
    output.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:archive.extractall(output,filter='data')
    cpp=output/'entry/src/main/cpp'
    for name in ['sftp_transfer.cpp','sftp_transfer.h']:shutil.copy2(current/name,cpp/name)
    p=cpp/'ssh_client.h';text=p.read_text();needle='    std::unique_ptr<TransferRequest> pendingTransfer_;'
    if text.count(needle)!=1 or 'abandonedUploads_' in text:raise ValueError('Unexpected source header')
    p.write_text(text.replace(needle,needle+'\n    // Accessed only by successive SSH workers, after joining the previous worker.\n    std::vector<PendingUpload> abandonedUploads_;'))
    p=cpp/'ssh_client.cpp';text=p.read_text();needle='        Set("connected", "SSH 登录成功，连接已建立");'
    if text.count(needle)!=1 or text.count('                request.reset();')!=1:raise ValueError('Unexpected SSH worker layout')
    text=text.replace(needle,OWNER_BLOCK+needle).replace('                request.reset();',PENDING_BLOCK+'                request.reset();');p.write_text(text)
    app=output/'AppScope/app.json5';text=app.read_text()
    if text.count('"com.example.har_scp"')!=1:raise ValueError('Unexpected source bundle')
    app.write_text(text.replace('"com.example.har_scp"',json.dumps(bundle)))
    diagnostic_files=[]
    if diagnostic:
        p=output/'entry/src/main/ets/components/SftpPanel.ets';text=p.read_text()
        start=text.index('  private async saveDownload(): Promise<void> {');end=text.index('\n  @Builder',start)
        fragment=Path(__file__).with_name('SftpExportProbe.ets.inc').read_text()
        text=text[:start]+fragment+text[end:]
        text="import { cryptoFramework } from '@kit.CryptoArchitectureKit';\nimport { hilog } from '@kit.PerformanceAnalysisKit';\nimport { BusinessError } from '@kit.BasicServicesKit';\n"+text
        field="  private downloadName: string = '';"
        if text.count(field)!=1:raise ValueError('Unexpected SFTP component fields')
        text=text.replace(field,field+'\n  private exportSequence: number = 0;');p.write_text(text)
        diagnostic_files=[p]
    files=[*(cpp/name for name in ['sftp_transfer.cpp','sftp_transfer.h','ssh_client.cpp','ssh_client.h']),*diagnostic_files]
    manifest={'base_commit':subprocess.check_output(['git','rev-parse',ref],cwd=source,text=True).strip(),'bundle':bundle,'cleanup_patch':'supplied working tree','export_diagnostic_build':diagnostic,'files':{str(p.relative_to(output)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    (output/'sftp-retest-manifest.json').write_text(json.dumps(manifest,indent=2));return manifest

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',type=Path,required=True);parser.add_argument('--fix-source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--ref',default='HEAD');parser.add_argument('--bundle',default='com.example.har_scp.retest');parser.add_argument('--export-diagnostics',action='store_true');args=parser.parse_args()
    result=prepare(args.source,args.fix_source,args.output,args.ref,args.bundle,args.export_diagnostics)
    print(json.dumps({'prepared':True,'base_commit':result['base_commit'],'export_diagnostic_build':result['export_diagnostic_build']}))
