"""Run the backend's bounded Python helper in a frozen spawn child, not EXE -c."""
import multiprocessing as mp
import os
import subprocess
import sys
from contextlib import contextmanager
from unittest.mock import patch

def _execute(script,args):
    # Public bulk-data helper does not need the premium key inherited by workers.
    os.environ.pop('OS_DATA_HUB_API_KEY',None)
    sys.argv=['backend-helper',*args]
    exec(compile(script,'<backend-helper>','exec'),{'__name__':'__main__'})

@contextmanager
def frozen_scripts():
    original=subprocess.run
    def run(command,*args,**kwargs):
        if not (isinstance(command,list) and len(command)>=3 and command[:2]==[sys.executable,'-c']):
            return original(command,*args,**kwargs)
        process=mp.get_context('spawn').Process(target=_execute,args=(command[2],command[3:]))
        process.start();process.join(kwargs.get('timeout'))
        if process.is_alive():process.terminate();process.join();raise subprocess.TimeoutExpired(['backend-helper'],kwargs.get('timeout'))
        result=subprocess.CompletedProcess(['backend-helper'],process.exitcode,stdout=b'',stderr=b'')
        if kwargs.get('check') and process.exitcode:raise subprocess.CalledProcessError(process.exitcode,['backend-helper'])
        return result
    if getattr(sys,'frozen',False):
        with patch.object(subprocess,'run',run):yield
    else:yield
