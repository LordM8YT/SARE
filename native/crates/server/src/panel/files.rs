//! Safe writing of the panel's own files and of cfg files.
use std::{
    fs, io,
    io::Write,
    path::{Path, PathBuf},
};

/// Replaces a file in one step. Only the server's user may read a new file;
/// an existing one keeps its permissions.
pub fn write_private(path: &Path, data: &[u8]) -> io::Result<()> {
    if let Some(folder) = path.parent().filter(|f| !f.as_os_str().is_empty()) {
        fs::create_dir_all(folder)?;
    }
    let mut temp = path.as_os_str().to_owned();
    temp.push(".tmp");
    let temp = PathBuf::from(temp);
    let _ = fs::remove_file(&temp);
    let mut file = private(fs::OpenOptions::new().create_new(true)).open(&temp)?;
    file.write_all(data)?;
    file.sync_all()?;
    drop(file);
    if let Ok(old) = fs::metadata(path) {
        fs::set_permissions(&temp, old.permissions())?;
    }
    fs::rename(&temp, path)
}
/// Opens a file to add lines at its end.
pub fn append(path: &Path) -> io::Result<fs::File> {
    if let Some(folder) = path.parent().filter(|f| !f.as_os_str().is_empty()) {
        fs::create_dir_all(folder)?;
    }
    private(fs::OpenOptions::new().create(true).append(true)).open(path)
}
fn private(options: &mut fs::OpenOptions) -> &mut fs::OpenOptions {
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(options, 0o600);
    options.write(true)
}
