"""Prepare a committed-source isolated app and strict Native contract test runner."""
import argparse,json,shutil,subprocess,tarfile,io
from pathlib import Path

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--ref',default='HEAD');p.add_argument('--bundle',default='com.example.har_scp.acceptance');args=p.parse_args()
 if args.output.exists():p.error('Output must be a new directory')
 if not args.bundle.startswith('com.example.har_scp.') or not args.bundle.replace('.','').replace('_','').isalnum():p.error('Use an isolated bundle identifier')
 archive=subprocess.run(['git','archive',args.ref],cwd=args.source,capture_output=True,check=True).stdout
 args.output.mkdir(parents=True)
 with tarfile.open(fileobj=io.BytesIO(archive)) as tar:tar.extractall(args.output,filter='data')
 app=args.output/'AppScope/app.json5';s=app.read_text();s=s.replace('"com.example.har_scp"',json.dumps(args.bundle));app.write_text(s)
 target=args.output/'entry/src/ohosTest';(target/'ets/testrunner').mkdir(parents=True,exist_ok=True)
 (target/'ets/testrunner/OpenHarmonyTestRunner.ets').write_text("import { abilityDelegatorRegistry, TestRunner } from '@kit.TestKit';\nimport { Hypium } from '@ohos/hypium';\nimport testsuite from '../test/List.test';\nexport default class OpenHarmonyTestRunner implements TestRunner {\n  onPrepare(): void {}\n  onRun(): void { Hypium.hypiumTest(abilityDelegatorRegistry.getAbilityDelegator(), abilityDelegatorRegistry.getArguments(), testsuite); }\n}\n")
 shutil.copy2(Path(__file__).with_name('NativeContract.test.ets'),target/'ets/test/NativeContract.test.ets')
 (target/'ets/testability/pages').mkdir(parents=True,exist_ok=True)
 (target/'resources/base/profile').mkdir(parents=True,exist_ok=True)
 (target/'resources/base/profile/test_pages.json').write_text('{"src":["testability/pages/Index"]}')
 (target/'ets/testability/TestAbility.ets').write_text("import { UIAbility } from '@kit.AbilityKit';\nexport default class TestAbility extends UIAbility {}\n")
 (target/'ets/testability/pages/Index.ets').write_text("@Entry\n@Component\nstruct Index { build() { Text('Native device tests'); } }\n")
 (target/'ets/test/List.test.ets').write_text("import nativeContractTest from './NativeContract.test';\nexport default function testsuite() { nativeContractTest(); }\n")
 print(json.dumps({'prepared':True,'source_commit':subprocess.check_output(['git','rev-parse',args.ref],cwd=args.source,text=True).strip(),'business_source_changed':False,'bundle_isolated':True}))
if __name__=='__main__':main()
