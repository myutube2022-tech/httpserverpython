a simple python3 http server with basic password for uploading and downloading files 
	UI should be responsive 
	UI have sorting of files 
	UI have view as list or thumnails etc 
	UI have option for multiple tabs side by side


  * drag and drop not working.
  * 
Run: python3 fileserver.py -d /path/to/share -p 8000 -u admin --password secret

if run only fileserver.py then password is provided by terminal


Optimization Tip: You can adjust the maximum upload size via --max-upload-mb (default 200). For production use, consider setting a strong password and binding to 127.0.0.1 if external access isn't needed.
