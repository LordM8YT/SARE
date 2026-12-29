use winit::{application::ApplicationHandler,event::WindowEvent,event_loop::*,window::*};
struct A(Option<Window>);
impl ApplicationHandler for A{
 fn resumed(&mut self,e:&ActiveEventLoop){self.0=Some(e.create_window(Window::default_attributes().with_title("SARE")).unwrap());e.set_control_flow(ControlFlow::WaitUntil(std::time::Instant::now()+std::time::Duration::from_secs(2)));}
 fn window_event(&mut self,_:&ActiveEventLoop,_:WindowId,_:WindowEvent){}
 fn new_events(&mut self,e:&ActiveEventLoop,c:winit::event::StartCause){if matches!(c,winit::event::StartCause::ResumeTimeReached{..}){e.exit()}}
}
#[cfg(windows)]
fn shown()->bool{use windows_sys::Win32::UI::WindowsAndMessaging::*;let t:Vec<u16>="SARE\0".encode_utf16().collect();unsafe{let h=FindWindowW(std::ptr::null(),t.as_ptr());!h.is_null()&&IsWindowVisible(h)!=0}}
#[cfg(not(windows))]
fn shown()->bool{false}
fn main(){let hide=std::env::args().nth(1).is_some();let l=EventLoop::new().unwrap();let mut a=A(None);l.run_app(&mut a).unwrap();
 if hide{a.0.as_ref().unwrap().set_visible(false)} println!("hide={hide} before drop: {}",shown());drop(a);std::thread::sleep(std::time::Duration::from_secs(2));println!("hide={hide} 2 s after drop: {}",shown());}
