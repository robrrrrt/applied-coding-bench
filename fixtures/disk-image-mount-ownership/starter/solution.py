import subprocess,tempfile
from pathlib import Path
def mount_image(dmg):
    mount=Path(tempfile.mkdtemp(prefix='update-mount-'))
    subprocess.run(['/usr/sbin/diskutil','image','attach','--readOnly','--nobrowse','--mountPoint',str(mount),str(dmg)],check=True,capture_output=True)
    return mount
def eject_image(mountpoint):
    subprocess.run(['/usr/sbin/diskutil','eject','force',str(mountpoint)],check=True,capture_output=True)
