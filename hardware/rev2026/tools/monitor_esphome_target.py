"""Read-only wireless target capture. No reboot, GPIO, or firing commands.
Usage: uv run --with aioesphomeapi --with pyyaml python monitor_esphome_target.py IP SECRETS_YAML [SECONDS]
"""
import asyncio, json, sys, time
from pathlib import Path
import yaml
from aioesphomeapi import APIClient

async def main():
    secret=yaml.safe_load(Path(sys.argv[2]).read_text())
    client=APIClient(sys.argv[1],6053,None,noise_psk=secret['emfi_target_api_key'])
    await client.connect(login=True)
    info=await client.device_info()
    print('Connected:', info.name, info.mac_address, flush=True)
    entities,_=await client.list_entities_services()
    names={e.key:e.name for e in entities}
    def update(state):
        print(json.dumps({'time':time.time(),'name':names.get(state.key,str(state.key)),'state':getattr(state,'state',None)}),flush=True)
    client.subscribe_states(update)
    await asyncio.sleep(float(sys.argv[3]) if len(sys.argv)>3 else 30)
    await client.disconnect()
asyncio.run(main())
