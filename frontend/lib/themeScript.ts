export const THEME_KEY = "wyckoff.theme";      // localStorage: chỉ có khi chọn khác giao diện của máy

/** Chạy trong <head> trước khi vẽ trang, để không nháy từ sáng sang tối (tách riêng vì layout chạy ở máy chủ). */
export const THEME_SCRIPT = `try{var t=localStorage.getItem("${THEME_KEY}");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;
