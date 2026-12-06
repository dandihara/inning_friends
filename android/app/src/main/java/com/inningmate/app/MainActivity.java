package com.inningmate.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.Toast;

/**
 * 1차 테스트본 셸. 웹앱을 그대로 WebView로 띄운다.
 *
 * - 서버 주소는 빌드 기본값(BuildConfig.DEFAULT_SERVER_URL)에서 시작하고,
 *   접속 실패 시나 뒤로가기 메뉴에서 바꿀 수 있다(기기에 저장).
 * - 같은 서버 주소의 페이지만 앱 안에서 연다. 그 밖의 링크(예: "YouTube에서 열기")는
 *   기기 브라우저/YouTube 앱으로 넘긴다. 쇼츠 임베드(iframe)는 앱 안에서 재생된다.
 */
public class MainActivity extends Activity {
    private static final String PREFS = "inningmate";
    private static final String KEY_SERVER = "server_url";

    private WebView web;
    private FrameLayout root;
    private View fullscreenView;
    private WebChromeClient.CustomViewCallback fullscreenCallback;
    private boolean errorShown = false;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        root = new FrameLayout(this);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#F7F4EB"));
        root.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportMultipleWindows(false);
        s.setUserAgentString(s.getUserAgentString() + " InningmateAndroid/" + BuildConfig.VERSION_NAME);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri uri = req.getUrl();
                if (isOwnServer(uri)) return false;
                openExternal(uri);
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) showServerDialog("서버에 연결하지 못했어요.\n" + err.getDescription());
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                errorShown = false;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onShowCustomView(View view, CustomViewCallback callback) {
                if (fullscreenView != null) { callback.onCustomViewHidden(); return; }
                fullscreenView = view;
                fullscreenCallback = callback;
                root.addView(view, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
                web.setVisibility(View.GONE);
            }

            @Override
            public void onHideCustomView() { exitFullscreen(); }
        });

        if (savedInstanceState != null) web.restoreState(savedInstanceState);
        else web.loadUrl(serverUrl());
    }

    private String serverUrl() {
        SharedPreferences p = getSharedPreferences(PREFS, MODE_PRIVATE);
        return p.getString(KEY_SERVER, BuildConfig.DEFAULT_SERVER_URL);
    }

    private boolean isOwnServer(Uri uri) {
        Uri base = Uri.parse(serverUrl());
        return base.getHost() != null && base.getHost().equalsIgnoreCase(uri.getHost())
                && base.getPort() == uri.getPort()
                && String.valueOf(base.getScheme()).equalsIgnoreCase(uri.getScheme());
    }

    private void openExternal(Uri uri) {
        String scheme = uri.getScheme();
        if (!"http".equals(scheme) && !"https".equals(scheme)) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "열 수 있는 앱이 없어요.", Toast.LENGTH_SHORT).show();
        }
    }

    private void exitFullscreen() {
        if (fullscreenView == null) return;
        root.removeView(fullscreenView);
        fullscreenView = null;
        web.setVisibility(View.VISIBLE);
        if (fullscreenCallback != null) fullscreenCallback.onCustomViewHidden();
        fullscreenCallback = null;
    }

    private void showServerDialog(String message) {
        if (errorShown || isFinishing()) return;
        errorShown = true;
        final EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(serverUrl());
        input.setSelectAllOnFocus(true);
        new AlertDialog.Builder(this)
                .setTitle("서버 주소")
                .setMessage(message + "\n\n맥과 같은 Wi-Fi에서 http://<맥 IP>:8766 형태로 입력하세요.")
                .setView(input)
                .setPositiveButton("다시 연결", (d, w) -> {
                    String url = input.getText().toString().trim().replaceAll("/+$", "");
                    if (!url.startsWith("http://") && !url.startsWith("https://")) url = "http://" + url;
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_SERVER, url).apply();
                    errorShown = false;
                    web.loadUrl(url);
                })
                .setNegativeButton("닫기", (d, w) -> errorShown = false)
                .setOnCancelListener(d -> errorShown = false)
                .show();
    }

    @Override
    public void onBackPressed() {
        if (fullscreenView != null) { exitFullscreen(); return; }
        if (web.canGoBack()) { web.goBack(); return; }
        new AlertDialog.Builder(this)
                .setItems(new CharSequence[]{"앱 종료", "서버 주소 변경", "새로고침"}, (d, which) -> {
                    if (which == 0) finish();
                    else if (which == 1) showServerDialog("현재 접속 주소를 바꿀 수 있어요.");
                    else web.reload();
                })
                .show();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
        web.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onDestroy() {
        root.removeAllViews();
        web.destroy();
        super.onDestroy();
    }
}
