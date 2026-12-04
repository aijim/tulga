"""Count public saved τ² tool-result sizes without printing contents."""
import argparse,json
from pathlib import Path

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--root',default='/tmp/tulga-cross-tau2/data/tau2/results/final');root=Path(parser.parse_args().root)
 for domain in ('retail','airline','telecom'):
  path=root/f'gpt-4.1-mini-2025-04-14_{domain}_base_gpt-4.1-2025-04-14_4trials.json'
  data=json.loads(path.read_text());sizes=[]
  for simulation in data['simulations']:
   for message in simulation.get('messages',[]):
    if message.get('role')=='tool' and isinstance(message.get('content'),str):sizes.append(len(message['content'].encode()))
  print(domain,'simulations',len(data['simulations']),'tool results',len(sizes),'maximum bytes',max(sizes,default=0),'over 16000',sum(s>16000 for s in sizes))
if __name__=='__main__':main()
