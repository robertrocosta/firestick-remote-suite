#!/usr/bin/env python3
"""Gera stubs mínimos de compilação Android SDK em stub_src/ para o javac/ecj."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STUB_SRC = ROOT / "stub_src"

STUBS: dict[str, str] = {
    "android/os/Bundle.java": """\
package android.os;
public class Bundle {
}
""",
    "android/os/Build.java": """\
package android.os;
public class Build {
    public static String MODEL = "";
    public static class VERSION {
        public static int SDK_INT = 34;
    }
}
""",
    "android/os/VibrationEffect.java": """\
package android.os;
public abstract class VibrationEffect {
    public static final int DEFAULT_AMPLITUDE = -1;
    public static VibrationEffect createOneShot(long milliseconds, int amplitude) { return null; }
}
""",
    "android/os/Vibrator.java": """\
package android.os;
public abstract class Vibrator {
    public boolean hasVibrator() { return false; }
    public void vibrate(long milliseconds) {}
    public void vibrate(VibrationEffect vibe) {}
}
""",
    "android/content/DialogInterface.java": """\
package android.content;
public interface DialogInterface {
    void dismiss();
    void cancel();
    interface OnClickListener {
        void onClick(DialogInterface dialog, int which);
    }
}
""",
    "android/content/SharedPreferences.java": """\
package android.content;
public interface SharedPreferences {
    String getString(String key, String defValue);
    int getInt(String key, int defValue);
    Editor edit();
    interface Editor {
        Editor putString(String key, String value);
        Editor putInt(String key, int value);
        void apply();
        boolean commit();
    }
}
""",
    "android/content/res/ColorStateList.java": """\
package android.content.res;
public class ColorStateList {
    public static ColorStateList valueOf(int color) { return new ColorStateList(); }
}
""",
    "android/util/DisplayMetrics.java": """\
package android.util;
public class DisplayMetrics {
    public float density;
    public int widthPixels;
    public int heightPixels;
}
""",
    "android/util/TypedValue.java": """\
package android.util;
public class TypedValue {
    public static final int COMPLEX_UNIT_PX = 0;
    public static final int COMPLEX_UNIT_DIP = 1;
    public static final int COMPLEX_UNIT_SP = 2;
}
""",
    "android/content/res/Resources.java": """\
package android.content.res;
import android.util.DisplayMetrics;
public class Resources {
    public DisplayMetrics getDisplayMetrics() { return new DisplayMetrics(); }
}
""",
    "android/content/Context.java": """\
package android.content;
import android.content.res.Resources;
import java.io.File;
public abstract class Context {
    public static final int MODE_PRIVATE = 0;
    public static final String VIBRATOR_SERVICE = "vibrator";
    public static final String WIFI_SERVICE = "wifi";
    public Context getApplicationContext() { return this; }
    public SharedPreferences getSharedPreferences(String name, int mode) { return null; }
    public Object getSystemService(String name) { return null; }
    public File getFilesDir() { return null; }
    public Resources getResources() { return new Resources(); }
}
""",
    "android/net/wifi/WifiInfo.java": """\
package android.net.wifi;
public class WifiInfo {
    public int getIpAddress() { return 0; }
}
""",
    "android/net/wifi/WifiManager.java": """\
package android.net.wifi;
public class WifiManager {
    public WifiInfo getConnectionInfo() { return null; }
}
""",
    "android/graphics/Color.java": """\
package android.graphics;
public class Color {
    public static final int WHITE = 0xFFFFFFFF;
    public static final int BLACK = 0xFF000000;
    public static final int TRANSPARENT = 0x00000000;
}
""",
    "android/graphics/Typeface.java": """\
package android.graphics;
public class Typeface {
    public static final int NORMAL = 0;
    public static final int BOLD = 1;
}
""",
    "android/graphics/drawable/Drawable.java": """\
package android.graphics.drawable;
public abstract class Drawable {
}
""",
    "android/graphics/drawable/GradientDrawable.java": """\
package android.graphics.drawable;
public class GradientDrawable extends Drawable {
    public static final int RECTANGLE = 0;
    public static final int OVAL = 1;
    public void setShape(int shape) {}
    public void setColor(int argb) {}
    public void setCornerRadius(float radius) {}
    public void setStroke(int width, int color) {}
}
""",
    "android/graphics/drawable/RippleDrawable.java": """\
package android.graphics.drawable;
import android.content.res.ColorStateList;
public class RippleDrawable extends Drawable {
    public RippleDrawable(ColorStateList color, Drawable content, Drawable mask) {}
}
""",
    "android/text/Editable.java": """\
package android.text;
public interface Editable extends CharSequence {
}
""",
    "android/text/InputType.java": """\
package android.text;
public interface InputType {
    int TYPE_CLASS_TEXT = 1;
    int TYPE_TEXT_VARIATION_URI = 16;
}
""",
    "android/text/TextWatcher.java": """\
package android.text;
public interface TextWatcher {
    void beforeTextChanged(CharSequence s, int start, int count, int after);
    void onTextChanged(CharSequence s, int start, int before, int count);
    void afterTextChanged(Editable s);
}
""",
    "android/view/Gravity.java": """\
package android.view;
public class Gravity {
    public static final int TOP = 48;
    public static final int CENTER_VERTICAL = 16;
    public static final int CENTER_HORIZONTAL = 1;
    public static final int CENTER = 17;
}
""",
    "android/view/KeyEvent.java": """\
package android.view;
public class KeyEvent {
    public static final int ACTION_DOWN = 0;
    public static final int KEYCODE_ENTER = 66;
    public int getAction() { return 0; }
    public int getKeyCode() { return 0; }
}
""",
    "android/view/inputmethod/EditorInfo.java": """\
package android.view.inputmethod;
public class EditorInfo {
    public static final int IME_ACTION_SEND = 4;
    public static final int IME_ACTION_DONE = 6;
}
""",
    "android/view/View.java": """\
package android.view;
import android.content.Context;
import android.graphics.drawable.Drawable;
public class View {
    public static final int VISIBLE = 0;
    public static final int INVISIBLE = 4;
    public static final int GONE = 8;
    public View(Context context) {}
    public void setBackground(Drawable background) {}
    public void setBackgroundColor(int color) {}
    public Drawable getBackground() { return null; }
    public void setPadding(int left, int top, int right, int bottom) {}
    public void setVisibility(int visibility) {}
    public int getVisibility() { return 0; }
    public void setMinimumWidth(int minWidth) {}
    public void setMinimumHeight(int minHeight) {}
    public void setOnClickListener(OnClickListener l) {}
    public void setOnLongClickListener(OnLongClickListener l) {}
    public interface OnClickListener {
        void onClick(View v);
    }
    public interface OnLongClickListener {
        boolean onLongClick(View v);
    }
}
""",
    "android/view/ViewGroup.java": """\
package android.view;
import android.content.Context;
public abstract class ViewGroup extends View {
    public ViewGroup(Context context) { super(context); }
    public void addView(View child) {}
    public void addView(View child, LayoutParams params) {}
    public void removeAllViews() {}
    public static class LayoutParams {
        public static final int MATCH_PARENT = -1;
        public static final int WRAP_CONTENT = -2;
        public int width;
        public int height;
        public LayoutParams(int width, int height) {
            this.width = width;
            this.height = height;
        }
    }
    public static class MarginLayoutParams extends LayoutParams {
        public int leftMargin;
        public int topMargin;
        public int rightMargin;
        public int bottomMargin;
        public MarginLayoutParams(int width, int height) { super(width, height); }
        public void setMargins(int left, int top, int right, int bottom) {
            this.leftMargin = left;
            this.topMargin = top;
            this.rightMargin = right;
            this.bottomMargin = bottom;
        }
    }
}
""",
    "android/view/Window.java": """\
package android.view;
public abstract class Window {
    public abstract void setStatusBarColor(int color);
    public abstract void setNavigationBarColor(int color);
}
""",
    "android/widget/LinearLayout.java": """\
package android.widget;
import android.content.Context;
import android.view.ViewGroup;
public class LinearLayout extends ViewGroup {
    public static final int HORIZONTAL = 0;
    public static final int VERTICAL = 1;
    public LinearLayout(Context context) { super(context); }
    public void setOrientation(int orientation) {}
    public void setGravity(int gravity) {}
    public static class LayoutParams extends ViewGroup.MarginLayoutParams {
        public float weight;
        public int gravity = -1;
        public LayoutParams(int width, int height) { super(width, height); }
        public LayoutParams(int width, int height, float weight) {
            super(width, height);
            this.weight = weight;
        }
    }
}
""",
    "android/widget/FrameLayout.java": """\
package android.widget;
import android.content.Context;
import android.view.ViewGroup;
public class FrameLayout extends ViewGroup {
    public FrameLayout(Context context) { super(context); }
    public static class LayoutParams extends ViewGroup.MarginLayoutParams {
        public int gravity = -1;
        public LayoutParams(int width, int height) { super(width, height); }
    }
}
""",
    "android/widget/ScrollView.java": """\
package android.widget;
import android.content.Context;
public class ScrollView extends FrameLayout {
    public ScrollView(Context context) { super(context); }
    public void setFillViewport(boolean fillViewport) {}
}
""",
    "android/widget/TextView.java": """\
package android.widget;
import android.content.Context;
import android.graphics.Typeface;
import android.text.TextWatcher;
import android.view.KeyEvent;
import android.view.View;
public class TextView extends View {
    public TextView(Context context) { super(context); }
    public void setText(CharSequence text) {}
    public CharSequence getText() { return ""; }
    public void setHint(CharSequence hint) {}
    public void setHintTextColor(int color) {}
    public void setTextColor(int color) {}
    public void setTextSize(int unit, float size) {}
    public void setTypeface(Typeface tf, int style) {}
    public void setGravity(int gravity) {}
    public void setAllCaps(boolean allCaps) {}
    public void setSingleLine(boolean singleLine) {}
    public void setInputType(int type) {}
    public void setImeOptions(int imeOptions) {}
    public void setMinHeight(int minPixels) {}
    public void setMinWidth(int minPixels) {}
    public void addTextChangedListener(TextWatcher watcher) {}
    public void setOnEditorActionListener(OnEditorActionListener l) {}
    public interface OnEditorActionListener {
        boolean onEditorAction(TextView v, int actionId, KeyEvent event);
    }
}
""",
    "android/widget/Button.java": """\
package android.widget;
import android.content.Context;
public class Button extends TextView {
    public Button(Context context) { super(context); }
}
""",
    "android/widget/EditText.java": """\
package android.widget;
import android.content.Context;
import android.text.Editable;
public class EditText extends TextView {
    public EditText(Context context) { super(context); }
    @Override
    public Editable getText() { return null; }
}
""",
    "android/widget/Adapter.java": """\
package android.widget;
import android.view.View;
import android.view.ViewGroup;
public interface Adapter {
    int getCount();
    Object getItem(int position);
    View getView(int position, View convertView, ViewGroup parent);
}
""",
    "android/widget/ListAdapter.java": """\
package android.widget;
public interface ListAdapter extends Adapter {
}
""",
    "android/widget/BaseAdapter.java": """\
package android.widget;
public abstract class BaseAdapter implements ListAdapter {
    public void notifyDataSetChanged() {}
}
""",
    "android/widget/ArrayAdapter.java": """\
package android.widget;
import android.content.Context;
import android.view.View;
import android.view.ViewGroup;
import java.util.List;
public class ArrayAdapter<T> extends BaseAdapter {
    public ArrayAdapter(Context context, int resource, List<T> objects) {}
    @Override
    public int getCount() { return 0; }
    @Override
    public T getItem(int position) { return null; }
    @Override
    public View getView(int position, View convertView, ViewGroup parent) { return null; }
}
""",
    "android/widget/AdapterView.java": """\
package android.widget;
import android.content.Context;
import android.view.View;
import android.view.ViewGroup;
public abstract class AdapterView<T extends Adapter> extends ViewGroup {
    public AdapterView(Context context) { super(context); }
    public void setOnItemClickListener(OnItemClickListener listener) {}
    public interface OnItemClickListener {
        void onItemClick(AdapterView<?> parent, View view, int position, long id);
    }
}
""",
    "android/widget/ListView.java": """\
package android.widget;
import android.content.Context;
public class ListView extends AdapterView<ListAdapter> {
    public ListView(Context context) { super(context); }
    public void setAdapter(ListAdapter adapter) {}
}
""",
    "android/widget/Toast.java": """\
package android.widget;
import android.content.Context;
public class Toast {
    public static final int LENGTH_SHORT = 0;
    public static final int LENGTH_LONG = 1;
    public static Toast makeText(Context context, CharSequence text, int duration) { return new Toast(); }
    public void show() {}
}
""",
    "android/app/Activity.java": """\
package android.app;
import android.content.Context;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
public class Activity extends Context {
    protected void onCreate(Bundle savedInstanceState) {}
    protected void onDestroy() {}
    public void setContentView(View view) {}
    public Window getWindow() { return null; }
    public final void runOnUiThread(Runnable action) {}
}
""",
    "android/app/AlertDialog.java": """\
package android.app;
import android.content.Context;
import android.content.DialogInterface;
import android.view.View;
public class AlertDialog implements DialogInterface {
    @Override
    public void dismiss() {}
    @Override
    public void cancel() {}
    public static class Builder {
        public Builder(Context context) {}
        public Builder setTitle(CharSequence title) { return this; }
        public Builder setMessage(CharSequence message) { return this; }
        public Builder setView(View view) { return this; }
        public Builder setPositiveButton(CharSequence text, DialogInterface.OnClickListener listener) { return this; }
        public Builder setNegativeButton(CharSequence text, DialogInterface.OnClickListener listener) { return this; }
        public AlertDialog show() { return new AlertDialog(); }
    }
}
""",
}


def materialize() -> list[Path]:
    written = []
    for rel, code in STUBS.items():
        path = STUB_SRC / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="utf-8")
        written.append(path)
    return written


if __name__ == "__main__":
    paths = materialize()
    print(f"Materialized {len(paths)} stub files in {STUB_SRC}")
