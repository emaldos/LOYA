import argparse,os,subprocess,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS=os.path.join(ROOT,"tests")
SLOW_FACTORS={"test_ai_futures_integration":18,"test_flow_nodes":2}
def test_modules():
    return sorted(name[:-3] for name in os.listdir(TESTS) if name.startswith("test_") and name.endswith(".py"))
def weight(module):
    with open(os.path.join(TESTS,module+".py"),"rb") as handle:return max(1,handle.read().count(b"\n"))*SLOW_FACTORS.get(module,1)
def shards(count):
    buckets=[{"modules":[],"weight":0} for _ in range(count)]
    for module in sorted(test_modules(),key=lambda name:(-weight(name),name)):
        lightest=min(buckets,key=lambda bucket:bucket["weight"])
        lightest["modules"].append(module)
        lightest["weight"]+=weight(module)
    return [sorted(bucket["modules"]) for bucket in buckets]
def main(argv=None):
    parser=argparse.ArgumentParser(description="Run one part of the Python test suite, so CI can split the slow Windows run into parallel jobs.")
    parser.add_argument("shard",type=int,help="part number, starting at 1")
    parser.add_argument("count",type=int,help="number of parts")
    parser.add_argument("--list",action="store_true",help="print the modules of this part and stop")
    args=parser.parse_args(argv)
    if args.count<1 or not 1<=args.shard<=args.count:parser.error("shard must be between 1 and count")
    modules=shards(args.count)[args.shard-1]
    if args.list:
        print("\n".join(modules))
        return 0
    print("part %d of %d: %d test modules"%(args.shard,args.count,len(modules)),flush=True)
    return subprocess.call([sys.executable,"-m","unittest"]+modules,cwd=TESTS)
if __name__=="__main__":sys.exit(main())
