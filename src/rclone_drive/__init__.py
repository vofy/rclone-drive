"""Google Drive and OneDrive on Linux with rclone, like the Windows clients.

stream - the drive appears as a folder, files download when opened (rclone mount, systemd
         service), and an icon in the top bar shows the uploads and downloads still to do
mirror - a full two-way local copy that works offline (rclone bisync, systemd timer)
"""

__version__ = "0.3.0"
