"""Coletor opcional: apenas CPU, RAM e disco do sistema. Sem instalação automática."""
import argparse, getpass, json, subprocess, time, urllib.request, urllib.parse, urllib.error

def post(url, payload, headers=None, method='POST'):
    req=urllib.request.Request(url, json.dumps(payload).encode(), {'Content-Type':'application/json', **(headers or {})}, method=method)
    with urllib.request.urlopen(req, timeout=25) as r: return json.load(r)

def metrics():
    script=r'''$cpu=(Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average
$os=Get-CimInstance Win32_OperatingSystem
$d=Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$($env:SystemDrive)'"
if ($null -eq $cpu -or !$os.TotalVisibleMemorySize -or !$d.Size) { throw 'Medição indisponível' }
@{cpu=[math]::Round($cpu,1);ram=[math]::Round(100*(1-$os.FreePhysicalMemory/$os.TotalVisibleMemorySize),1);disk=[math]::Round(100*(1-$d.FreeSpace/$d.Size),1)} | ConvertTo-Json -Compress'''
    return json.loads(subprocess.check_output(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],timeout=30,text=True))

def main():
    p=argparse.ArgumentParser();p.add_argument('--project',required=True);p.add_argument('--device',required=True);p.add_argument('--interval',type=int,default=300);p.add_argument('--once',action='store_true');a=p.parse_args()
    if a.interval<300 or '/' in a.device: p.error('intervalo mínimo 300 segundos; ID sem barras')
    key=input('API key Web do Firebase: ').strip();email=input('E-mail da conta Agente: ').strip();password=getpass.getpass('Senha: ')
    base='https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key='+urllib.parse.quote(key)
    token=post(base,{'email':email,'password':password,'returnSecureToken':True});del password
    endpoint=f'https://firestore.googleapis.com/v1/projects/{urllib.parse.quote(a.project,safe="")}/databases/(default)/documents:commit'
    name=f'projects/{a.project}/databases/(default)/documents/telemetry/{a.device}'
    refreshed=time.monotonic()
    while True:
        try:
            if time.monotonic()-refreshed>2700:
                data=urllib.parse.urlencode({'grant_type':'refresh_token','refresh_token':token['refreshToken']}).encode()
                with urllib.request.urlopen('https://securetoken.googleapis.com/v1/token?key='+urllib.parse.quote(key),data,timeout=25) as r: t=json.load(r)
                token={'idToken':t['id_token'],'refreshToken':t['refresh_token']};refreshed=time.monotonic()
            m=metrics();fields={k:{'doubleValue':float(m[k])} for k in ('cpu','ram','disk')}
            post(endpoint,{'writes':[{'update':{'name':name,'fields':fields},'updateTransforms':[{'fieldPath':'receivedAt','setToServerValue':'REQUEST_TIME'}]}]}, {'Authorization':'Bearer '+token['idToken']})
            print('Medição enviada:',m,flush=True)
        except (urllib.error.URLError,ValueError,subprocess.SubprocessError,KeyError) as e:
            print('Falha de coleta/envio:',type(e).__name__,getattr(e,'code',''),flush=True)
            if a.once: raise SystemExit(1)
        if a.once: break
        time.sleep(a.interval)
if __name__=='__main__':
    try: main()
    except KeyboardInterrupt: print('\nColetor encerrado.')
