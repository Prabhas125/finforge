"""Run the prototype regression suite with all external Python sockets denied."""
import sys
import unittest


def loopback_only(event,args):
    if event=='socket.connect' and isinstance(args[1],tuple) and args[1][0] not in ('127.0.0.1','::1','localhost'):
        raise PermissionError('External network disabled during synthetic tests.')


if __name__=='__main__':
    sys.addaudithook(loopback_only)
    names=sys.argv[1:] or ['test_otp_routes','test_messaging','test_integrations','test_workflow','test_lending_upgrade','test_startup','test_document_qr']
    suite=unittest.defaultTestLoader.loadTestsFromNames(names)
    raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1)
