"""Local-only helper for a person with filesystem access to a rehearsal mailbox."""
import sys
from email.parser import BytesParser
from email.policy import default
from database import config,location

if __name__=='__main__':
    env=config()
    if env.get('OTP_TRANSPORT','local')!='local':
        raise SystemExit('Read your authorized email inbox. Local OTP inspection is disabled.')
    address=sys.argv[1] if len(sys.argv)>1 else input('Enter the full test email shown on the OTP screen: ').strip()
    paths=sorted((location(env)/'mailbox').glob('*.eml'),key=lambda p:p.stat().st_mtime_ns,reverse=True)
    for path in paths:
        msg=BytesParser(policy=default).parsebytes(path.read_bytes())
        if str(msg['To'])==address and 'verification' in str(msg['Subject']):
            print(msg.get_content())
            break
    else:
        print('No verification message for this test address.')
