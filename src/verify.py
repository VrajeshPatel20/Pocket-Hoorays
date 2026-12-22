"""Read-only Instagram account/authorization check; performs no publish."""
from .agents.publisher import Instagram
from .common import Veto
import sys
def main():
    try:
        client=Instagram(allow_discovery=True)
        client.check()
        print('Verified @'+client.username+' and available publishing quota; nothing published.')
        print('Set IG_USER_ID as a repository secret to the verified account ID: '+client.id)
    except Veto as e:
        print('Verification failed: '+str(e),file=sys.stderr);sys.exit(2)
if __name__=='__main__': main()
