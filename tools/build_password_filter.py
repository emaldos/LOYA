import argparse,math,os,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:sys.path.insert(0,ROOT)
from Cores.Services import password_leak_service as leak
def filter_size(entry_count,false_positive_rate):
    bit_count=max(8,int(math.ceil(-entry_count*math.log(false_positive_rate)/(math.log(2)**2))))
    hash_count=max(1,int(round(bit_count/entry_count*math.log(2))))
    return bit_count,hash_count
def read_entries(path,limit):
    entries=[]
    with open(path,"rb") as handle:
        for raw in handle:
            line=raw.decode("latin-1").rstrip("\r\n")
            if not line:continue
            entries.append(line.encode("latin-1"))
            if len(entries)>=limit:break
    return entries
def build(wordlist,output,limit,false_positive_rate):
    entries=read_entries(wordlist,limit)
    if not entries:raise ValueError("The wordlist has no entries.")
    bit_count,hash_count=filter_size(len(entries),false_positive_rate)
    bloom=leak.BloomFilter(bit_count,hash_count,len(entries),bytearray((bit_count+7)//8))
    for entry in entries:bloom.add(entry)
    os.makedirs(os.path.dirname(os.path.abspath(output)),exist_ok=True)
    leak.write_filter(output,bloom)
    return bloom
def main(argv=None):
    parser=argparse.ArgumentParser(description="Build the leaked password Bloom filter from a local wordlist (most common first).")
    parser.add_argument("wordlist",help="path to the wordlist, for example rockyou.txt")
    parser.add_argument("--output",default=leak.FILTER_PATH,help="filter file to write")
    parser.add_argument("--limit",type=int,default=1000000,help="how many lines from the top of the list to keep")
    parser.add_argument("--false-positive-rate",type=float,default=0.001,help="target false positive rate")
    arguments=parser.parse_args(argv)
    bloom=build(arguments.wordlist,arguments.output,arguments.limit,arguments.false_positive_rate)
    print(f"Wrote {arguments.output}: {bloom.entry_count} entries, {bloom.bit_count} bits, {bloom.hash_count} hashes, {os.path.getsize(arguments.output)} bytes.")
    return 0
if __name__=="__main__":
    raise SystemExit(main())
