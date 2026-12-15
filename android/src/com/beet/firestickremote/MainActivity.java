package com.beet.firestickremote;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.inputmethod.EditorInfo;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.File;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Controle remoto nativo para Amazon Fire TV Stick no Redmi Pad Pro (ADB TCP Wi-Fi).
 */
public class MainActivity extends Activity {
    private static final String PREFS = "firestick_prefs";
    private static final String KEY_IP = "target_ip";
    private static final String KEY_PORT = "target_port";
    private static final String KEY_CACHE_PREFIX = "app_pkg_";

    private static final int COL_BG = 0xFF080C14;
    private static final int COL_CARD = 0xFF101726;
    private static final int COL_INNER = 0xFF0B111E;
    private static final int COL_BTN = 0xFF1B2438;
    private static final int COL_BORDER = 0xFF293A58;
    private static final int COL_CYAN = 0xFF00E5FF;
    private static final int COL_ORANGE = 0xFFFF9900;
    private static final int COL_TEXT = 0xFFEEF6FF;
    private static final int COL_MUTED = 0xFF8FA3BF;
    private static final int COL_GREEN = 0xFF22C55E;
    private static final int COL_AMBER = 0xFFF59E0B;
    private static final int COL_RED = 0xFFFF3B5C;

    private final ExecutorService bg = Executors.newSingleThreadExecutor();
    private final ExecutorService netScanPool = Executors.newSingleThreadExecutor();

    private SharedPreferences prefs;
    private Vibrator vibrator;
    private AdbClient adb;
    private Map<String, String> resolvedAppsCache = new HashMap<String, String>();

    private View statusDot;
    private TextView statusTitle;
    private TextView statusSub;
    private TextView feedbackLabel;
    private LinearLayout connDrawer;
    private LinearLayout foundContainer;
    private EditText ipEdit;
    private EditText textEdit;
    private Button toggleConnBtn;

    private boolean connOpen = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        vibrator = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);

        Window win = getWindow();
        if (win != null) {
            win.setStatusBarColor(COL_BG);
            win.setNavigationBarColor(COL_BG);
        }

        for (AdbClient.AppDef app : AdbClient.DEFAULT_APPS) {
            String cached = prefs.getString(KEY_CACHE_PREFIX + app.id, "");
            if (cached != null && !cached.isEmpty()) {
                resolvedAppsCache.put(app.id, cached);
            }
        }

        buildUi();
        initCryptoAndAutoConnect();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (adb != null) {
            adb.disconnect();
        }
        bg.shutdownNow();
        netScanPool.shutdownNow();
    }

    private void initCryptoAndAutoConnect() {
        bg.execute(new Runnable() {
            @Override
            public void run() {
                try {
                    File keyDir = new File(getFilesDir(), "adb");
                    String identity = Build.MODEL != null ? Build.MODEL.replace(' ', '_') : "tablet";
                    AdbCrypto crypto = AdbCrypto.loadOrGenerate(keyDir, identity + "@firestick");
                    adb = new AdbClient(crypto);

                    final String savedIp = prefs.getString(KEY_IP, "");
                    if (savedIp != null && !savedIp.trim().isEmpty()) {
                        connectAsync(savedIp.trim());
                    } else {
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                setConnOpen(true);
                                setStatusState("unconfigured", "Configure o Fire Stick", "Toque em Buscar Wi-Fi ou digite o IP da TV");
                            }
                        });
                    }
                } catch (final Exception e) {
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            setStatusState("error", "Erro ao iniciar criptografia", String.valueOf(e.getMessage()));
                        }
                    });
                }
            }
        });
    }

    private void buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(COL_BG);
        scroll.setFillViewport(true);

        FrameLayout outer = new FrameLayout(this);
        outer.setPadding(dp(12), dp(12), dp(12), dp(18));
        scroll.addView(outer);

        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        FrameLayout.LayoutParams colLp = new FrameLayout.LayoutParams(
            dp(470),
            ViewGroup.LayoutParams.WRAP_CONTENT
        );
        colLp.gravity = Gravity.CENTER_HORIZONTAL | Gravity.TOP;
        // Garante ajuste em telas mais estreitas
        int screenWidth = getResources().getDisplayMetrics().widthPixels;
        if (screenWidth - dp(24) < dp(470)) {
            colLp.width = ViewGroup.LayoutParams.MATCH_PARENT;
        }
        outer.addView(column, colLp);

        // Card de Status & Conexao
        LinearLayout statusCard = makeCard(dp(12));
        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        );
        cardLp.bottomMargin = dp(10);
        column.addView(statusCard, cardLp);

        LinearLayout hdrRow = new LinearLayout(this);
        hdrRow.setOrientation(LinearLayout.HORIZONTAL);
        hdrRow.setGravity(Gravity.CENTER_VERTICAL);
        statusCard.addView(hdrRow);

        statusDot = new View(this);
        GradientDrawable dotBg = new GradientDrawable();
        dotBg.setShape(GradientDrawable.OVAL);
        dotBg.setColor(COL_AMBER);
        statusDot.setBackground(dotBg);
        LinearLayout.LayoutParams dotLp = new LinearLayout.LayoutParams(dp(12), dp(12));
        dotLp.rightMargin = dp(10);
        hdrRow.addView(statusDot, dotLp);

        LinearLayout titleWrap = new LinearLayout(this);
        titleWrap.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams twLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        hdrRow.addView(titleWrap, twLp);

        statusTitle = new TextView(this);
        statusTitle.setText("Fire Stick Controle");
        statusTitle.setTextColor(COL_TEXT);
        statusTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        statusTitle.setTypeface(null, Typeface.BOLD);
        titleWrap.addView(statusTitle);

        statusSub = new TextView(this);
        statusSub.setText("Inicializando...");
        statusSub.setTextColor(COL_MUTED);
        statusSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        titleWrap.addView(statusSub);

        toggleConnBtn = makePillButton("⚙ Conexao", COL_BTN, COL_BORDER, COL_TEXT, 12, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(15);
                setConnOpen(!connOpen);
            }
        });
        LinearLayout.LayoutParams connBtnLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(36));
        connBtnLp.rightMargin = dp(6);
        hdrRow.addView(toggleConnBtn, connBtnLp);

        Button helpBtn = makePillButton("?", COL_BTN, COL_CYAN, COL_CYAN, 14, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(15);
                showAdbHelpDialog();
            }
        });
        hdrRow.addView(helpBtn, new LinearLayout.LayoutParams(dp(38), dp(36)));

        // Drawer expansivel de configuracao IP / Wi-Fi
        connDrawer = new LinearLayout(this);
        connDrawer.setOrientation(LinearLayout.VERTICAL);
        connDrawer.setBackground(makeRoundedBox(COL_INNER, COL_BORDER, dp(10)));
        connDrawer.setPadding(dp(10), dp(10), dp(10), dp(10));
        LinearLayout.LayoutParams drawerLp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        );
        drawerLp.topMargin = dp(10);
        connDrawer.setVisibility(View.GONE);
        statusCard.addView(connDrawer, drawerLp);

        LinearLayout ipRow = new LinearLayout(this);
        ipRow.setOrientation(LinearLayout.HORIZONTAL);
        ipRow.setGravity(Gravity.CENTER_VERTICAL);
        connDrawer.addView(ipRow);

        ipEdit = new EditText(this);
        ipEdit.setText(prefs.getString(KEY_IP, ""));
        ipEdit.setHint("IP do Fire Stick (ex: 192.168.x.x)");
        ipEdit.setHintTextColor(COL_MUTED);
        ipEdit.setTextColor(COL_TEXT);
        ipEdit.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        ipEdit.setSingleLine(true);
        ipEdit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        ipEdit.setBackground(makeRoundedBox(COL_BG, COL_BORDER, dp(8)));
        ipEdit.setPadding(dp(10), dp(8), dp(10), dp(8));
        ipEdit.setImeOptions(EditorInfo.IME_ACTION_DONE);
        ipEdit.setOnEditorActionListener(new TextView.OnEditorActionListener() {
            @Override
            public boolean onEditorAction(TextView v, int actionId, KeyEvent event) {
                connectAsync(ipEdit.getText().toString().trim());
                return true;
            }
        });
        ipRow.addView(ipEdit, new LinearLayout.LayoutParams(0, dp(42), 1f));

        Button connectBtn = makePillButton("Conectar", 0xFF0284C7, 0xFF38BDF8, Color.WHITE, 13, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(20);
                connectAsync(ipEdit.getText().toString().trim());
            }
        });
        LinearLayout.LayoutParams cbLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(42));
        cbLp.leftMargin = dp(8);
        ipRow.addView(connectBtn, cbLp);

        LinearLayout wifiActions = new LinearLayout(this);
        wifiActions.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams waLp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        );
        waLp.topMargin = dp(8);
        connDrawer.addView(wifiActions, waLp);

        Button discoverBtn = makePillButton("Buscar na Rede Wi-Fi", COL_BTN, COL_CYAN, COL_CYAN, 12, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(18);
                discoverWifiAsync();
            }
        });
        LinearLayout.LayoutParams dBtnLp = new LinearLayout.LayoutParams(0, dp(38), 1f);
        dBtnLp.rightMargin = dp(6);
        wifiActions.addView(discoverBtn, dBtnLp);

        Button discBtn = makePillButton("Desconectar", COL_BTN, COL_BORDER, COL_MUTED, 12, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(15);
                disconnectAsync();
            }
        });
        wifiActions.addView(discBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(38)));

        foundContainer = new LinearLayout(this);
        foundContainer.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams fcLp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        );
        fcLp.topMargin = dp(6);
        connDrawer.addView(foundContainer, fcLp);

        // Card principal do Controle
        LinearLayout remoteCard = makeCard(dp(14));
        column.addView(remoteCard, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        ));

        // Topo: Power, Titulo, Busca/Config TV
        LinearLayout topTools = new LinearLayout(this);
        topTools.setOrientation(LinearLayout.HORIZONTAL);
        topTools.setGravity(Gravity.CENTER_VERTICAL);
        remoteCard.addView(topTools);

        Button powerBtn = makePillButton("⏻", 0xFF2A1420, COL_RED, COL_RED, 18, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(30);
                sendKeyAsync("power", false);
            }
        });
        topTools.addView(powerBtn, new LinearLayout.LayoutParams(dp(50), dp(42)));

        TextView remoteBrand = new TextView(this);
        remoteBrand.setText("FIRE TV REMOTE");
        remoteBrand.setTextColor(COL_ORANGE);
        remoteBrand.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        remoteBrand.setTypeface(null, Typeface.BOLD);
        remoteBrand.setGravity(Gravity.CENTER);
        topTools.addView(remoteBrand, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        Button tvSettingsBtn = makePillButton("⚙ TV", COL_BTN, COL_BORDER, COL_TEXT, 13, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(18);
                launchAppAsync("settings", "Configuracoes");
            }
        });
        LinearLayout.LayoutParams tsLp = new LinearLayout.LayoutParams(dp(58), dp(42));
        tsLp.rightMargin = dp(6);
        topTools.addView(tvSettingsBtn, tsLp);

        Button searchKeyBtn = makePillButton("🔍", COL_BTN, COL_BORDER, COL_TEXT, 16, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(18);
                sendKeyAsync("search", false);
            }
        });
        topTools.addView(searchKeyBtn, new LinearLayout.LayoutParams(dp(46), dp(42)));

        // D-Pad 3x3 tatil
        LinearLayout dpadBox = new LinearLayout(this);
        dpadBox.setOrientation(LinearLayout.VERTICAL);
        dpadBox.setGravity(Gravity.CENTER_HORIZONTAL);
        LinearLayout.LayoutParams dpLp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        );
        dpLp.topMargin = dp(12);
        dpLp.bottomMargin = dp(10);
        remoteCard.addView(dpadBox, dpLp);

        dpadBox.addView(makeDpadRow(null, makeDpadButton("▲", "up", false), null));
        dpadBox.addView(makeDpadRow(
            makeDpadButton("◀", "left", false),
            makeDpadButton("OK", "ok", true),
            makeDpadButton("▶", "right", false)
        ));
        dpadBox.addView(makeDpadRow(null, makeDpadButton("▼", "down", false), null));

        // Navegacao
        LinearLayout navRow = makeEqualRow(dp(8));
        remoteCard.addView(navRow, topMarginLp(4));
        navRow.addView(makeRemoteAction("↩ Voltar", "back", false), equalLp(0, 48, 6));
        Button homeBtn = makeRemoteAction("⌂ Home", "home", true);
        navRow.addView(homeBtn, equalLp(3, 48, 3));
        navRow.addView(makeRemoteAction("☰ Menu", "menu", false), equalLp(6, 48, 0));

        // Midia
        LinearLayout mediaRow = makeEqualRow(dp(8));
        remoteCard.addView(mediaRow, topMarginLp(8));
        mediaRow.addView(makeRemoteAction("⏪ Voltar", "rewind", false), equalLp(0, 44, 6));
        mediaRow.addView(makeRemoteAction("⏯ Play/Pause", "play_pause", false), equalLp(3, 44, 3));
        mediaRow.addView(makeRemoteAction("⏩ Avancar", "fast_forward", false), equalLp(6, 44, 0));

        // Volume
        LinearLayout volRow = makeEqualRow(dp(8));
        remoteCard.addView(volRow, topMarginLp(8));
        volRow.addView(makeRemoteAction("🔉 Vol −", "vol_down", false), equalLp(0, 44, 6));
        volRow.addView(makeRemoteAction("🔇 Mudo", "mute", false), equalLp(3, 44, 3));
        volRow.addView(makeRemoteAction("🔊 Vol +", "vol_up", false), equalLp(6, 44, 0));

        // Digitar texto direto na TV
        TextView txtHdr = makeSectionLabel("DIGITAR NA TV");
        remoteCard.addView(txtHdr, topMarginLp(12));

        LinearLayout textRow = new LinearLayout(this);
        textRow.setOrientation(LinearLayout.HORIZONTAL);
        textRow.setGravity(Gravity.CENTER_VERTICAL);
        remoteCard.addView(textRow, topMarginLp(6));

        textEdit = new EditText(this);
        textEdit.setHint("Digite para enviar (Enter busca)...");
        textEdit.setHintTextColor(COL_MUTED);
        textEdit.setTextColor(COL_TEXT);
        textEdit.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        textEdit.setSingleLine(true);
        textEdit.setBackground(makeRoundedBox(COL_BG, COL_BORDER, dp(9)));
        textEdit.setPadding(dp(10), dp(8), dp(10), dp(8));
        textEdit.setImeOptions(EditorInfo.IME_ACTION_SEND);
        textEdit.setOnEditorActionListener(new TextView.OnEditorActionListener() {
            @Override
            public boolean onEditorAction(TextView v, int actionId, KeyEvent event) {
                sendTextAsync(true);
                return true;
            }
        });
        textRow.addView(textEdit, new LinearLayout.LayoutParams(0, dp(42), 1f));

        Button sendTxtBtn = makePillButton("Enviar", 0xFF0284C7, 0xFF38BDF8, Color.WHITE, 13, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(18);
                sendTextAsync(false);
            }
        });
        LinearLayout.LayoutParams stLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(42));
        stLp.leftMargin = dp(6);
        textRow.addView(sendTxtBtn, stLp);

        Button delBtn = makePillButton("⌫", COL_BTN, COL_BORDER, COL_TEXT, 14, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(15);
                sendKeyAsync("del", false);
            }
        });
        LinearLayout.LayoutParams dlLp = new LinearLayout.LayoutParams(dp(44), dp(42));
        dlLp.leftMargin = dp(6);
        textRow.addView(delBtn, dlLp);

        // Atalhos de Streaming
        LinearLayout appsHdrRow = new LinearLayout(this);
        appsHdrRow.setOrientation(LinearLayout.HORIZONTAL);
        appsHdrRow.setGravity(Gravity.CENTER_VERTICAL);
        remoteCard.addView(appsHdrRow, topMarginLp(14));

        TextView appsTitle = makeSectionLabel("STREAMING & APPS");
        appsHdrRow.addView(appsTitle, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        Button otherAppsBtn = makePillButton("Outros apps...", COL_BTN, COL_CYAN, COL_CYAN, 11, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(15);
                openPackagesDialog();
            }
        });
        appsHdrRow.addView(otherAppsBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(32)));

        LinearLayout row1 = makeEqualRow(dp(6));
        remoteCard.addView(row1, topMarginLp(6));
        LinearLayout row2 = makeEqualRow(dp(6));
        remoteCard.addView(row2, topMarginLp(6));

        for (int i = 0; i < AdbClient.DEFAULT_APPS.length; i++) {
            final AdbClient.AppDef app = AdbClient.DEFAULT_APPS[i];
            Button appBtn = makePillButton(app.label, app.colorHex, 0x33FFFFFF, Color.WHITE, 12, new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    vibrateTap(22);
                    launchAppAsync(app.id, app.label);
                }
            });
            LinearLayout targetRow = (i < 3) ? row1 : row2;
            int rightM = ((i == 2) || (i == 4)) ? 0 : 6;
            targetRow.addView(appBtn, equalLp(0, 44, rightM));
        }
        // Espacador invisivel na 2a linha (3a coluna) para alinhamento simetrico
        View spacer = new View(this);
        row2.addView(spacer, equalLp(0, 44, 0));

        // Feedback de comando
        feedbackLabel = new TextView(this);
        feedbackLabel.setText("Pronto.");
        feedbackLabel.setTextColor(COL_MUTED);
        feedbackLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        feedbackLabel.setGravity(Gravity.CENTER);
        remoteCard.addView(feedbackLabel, topMarginLp(12));

        setContentView(scroll);
    }

    private void connectAsync(final String ip) {
        if (ip == null || ip.isEmpty()) {
            setFeedback("Informe o IP do Fire Stick.", true);
            return;
        }
        setStatusState("connecting", "Conectando a " + ip + "...", "Se aparecer na TV, marque Sempre permitir e de OK");
        bg.execute(new Runnable() {
            @Override
            public void run() {
                try {
                    String model = adb.connect(ip, AdbClient.DEFAULT_PORT);
                    prefs.edit().putString(KEY_IP, ip).putInt(KEY_PORT, AdbClient.DEFAULT_PORT).apply();
                    final String shownModel = (model == null || model.isEmpty()) ? "Fire TV Stick" : model;
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            ipEdit.setText(ip);
                            setStatusState("connected", "Conectado • " + ip, shownModel);
                            setFeedback("Conectado a " + shownModel, false);
                            setConnOpen(false);
                        }
                    });
                } catch (final Exception e) {
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            setStatusState("error", "Nao conectado (" + ip + ")", String.valueOf(e.getMessage()));
                            setFeedback(String.valueOf(e.getMessage()), true);
                        }
                    });
                }
            }
        });
    }

    private void disconnectAsync() {
        bg.execute(new Runnable() {
            @Override
            public void run() {
                if (adb != null) {
                    adb.disconnect();
                }
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        setStatusState("disconnected", "Desconectado", "Toque em Conectar ou Buscar Wi-Fi");
                        setFeedback("Desconectado.", false);
                    }
                });
            }
        });
    }

    private void discoverWifiAsync() {
        setFeedback("Procurando Fire Stick na rede Wi-Fi...", false);
        foundContainer.removeAllViews();
        final String wifiIp = getWifiIpAddress();
        netScanPool.execute(new Runnable() {
            @Override
            public void run() {
                final List<String> found = AdbClient.discoverDevices(AdbClient.DEFAULT_PORT, wifiIp);
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        foundContainer.removeAllViews();
                        if (found.isEmpty()) {
                            setFeedback("Nenhum Fire Stick com ADB (5555) encontrado no Wi-Fi.", true);
                            return;
                        }
                        for (final String devIp : found) {
                            Button chip = makePillButton("Usar " + devIp, COL_BTN, COL_CYAN, COL_CYAN, 12, new View.OnClickListener() {
                                @Override
                                public void onClick(View v) {
                                    vibrateTap(18);
                                    ipEdit.setText(devIp);
                                    connectAsync(devIp);
                                }
                            });
                            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                                ViewGroup.LayoutParams.WRAP_CONTENT,
                                dp(34)
                            );
                            lp.rightMargin = dp(6);
                            foundContainer.addView(chip, lp);
                            if (found.size() == 1) {
                                ipEdit.setText(devIp);
                            }
                        }
                        setFeedback(found.size() + " dispositivo(s) encontrado(s) na rede.", false);
                    }
                });
            }
        });
    }

    private void sendKeyAsync(final String keyName, final boolean longPress) {
        bg.execute(new Runnable() {
            @Override
            public void run() {
                try {
                    if (adb == null) {
                        throw new IllegalStateException("Inicializando...");
                    }
                    final String msg = adb.sendKey(keyName, longPress);
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            setFeedback(msg, false);
                        }
                    });
                } catch (final Exception e) {
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            setFeedback(String.valueOf(e.getMessage()), true);
                        }
                    });
                }
            }
        });
    }

    private void sendTextAsync(final boolean pressEnter) {
        final String txt = textEdit.getText().toString();
        if (txt.trim().isEmpty()) {
            setFeedback("Digite algum texto primeiro.", true);
            return;
        }
        bg.execute(new Runnable() {
            @Override
            public void run() {
                try {
                    if (adb == null) {
                        throw new IllegalStateException("Inicializando...");
                    }
                    adb.sendText(txt, pressEnter);
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            textEdit.setText("");
                            setFeedback("Texto enviado para a TV.", false);
                        }
                    });
                } catch (final Exception e) {
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            setFeedback(String.valueOf(e.getMessage()), true);
                        }
                    });
                }
            }
        });
    }

    private void launchAppAsync(final String appIdOrPkg, final String label) {
        setFeedback("Abrindo " + label + "...", false);
        bg.execute(new Runnable() {
            @Override
            public void run() {
                try {
                    if (adb == null) {
                        throw new IllegalStateException("Inicializando...");
                    }
                    final String pkg = adb.launchApp(appIdOrPkg, resolvedAppsCache);
                    if (!appIdOrPkg.equals(pkg) && !"settings".equals(appIdOrPkg)) {
                        prefs.edit().putString(KEY_CACHE_PREFIX + appIdOrPkg, pkg).apply();
                    }
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            setFeedback("Aberto: " + label + " (" + pkg + ")", false);
                        }
                    });
                } catch (final Exception e) {
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            setFeedback(String.valueOf(e.getMessage()), true);
                        }
                    });
                }
            }
        });
    }

    private void openPackagesDialog() {
        setFeedback("Buscando aplicativos na TV...", false);
        bg.execute(new Runnable() {
            @Override
            public void run() {
                try {
                    if (adb == null) {
                        throw new IllegalStateException("Inicializando...");
                    }
                    final List<String> allPkgs = adb.listInstalledPackages(true);
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            showPackagesChooser(allPkgs);
                        }
                    });
                } catch (final Exception e) {
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            setFeedback(String.valueOf(e.getMessage()), true);
                        }
                    });
                }
            }
        });
    }

    private void showPackagesChooser(final List<String> allPkgs) {
        LinearLayout wrap = new LinearLayout(this);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setBackgroundColor(COL_CARD);
        wrap.setPadding(dp(14), dp(10), dp(14), dp(10));

        final EditText filterEdit = new EditText(this);
        filterEdit.setHint("Filtrar (ex: netflix, spotify, hbo)...");
        filterEdit.setTextColor(COL_TEXT);
        filterEdit.setHintTextColor(COL_MUTED);
        filterEdit.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        filterEdit.setSingleLine(true);
        filterEdit.setPadding(dp(10), dp(8), dp(10), dp(8));
        filterEdit.setBackground(makeRoundedBox(COL_INNER, COL_BORDER, dp(10)));
        wrap.addView(filterEdit);

        final List<String> filtered = new ArrayList<String>(allPkgs);
        final ArrayAdapter<String> adapter = new ArrayAdapter<String>(this, 0, filtered) {
            @Override
            public View getView(int position, View convertView, ViewGroup parent) {
                TextView tv = (convertView instanceof TextView)
                    ? (TextView) convertView
                    : new TextView(MainActivity.this);
                tv.setText(getItem(position));
                tv.setTextColor(COL_TEXT);
                tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
                tv.setPadding(dp(10), dp(10), dp(10), dp(10));
                return tv;
            }
        };
        ListView lv = new ListView(this);
        lv.setAdapter(adapter);
        LinearLayout.LayoutParams lvLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(320));
        lvLp.topMargin = dp(8);
        wrap.addView(lv, lvLp);

        filterEdit.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}

            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {
                String q = s.toString().trim().toLowerCase(Locale.ROOT);
                filtered.clear();
                for (String pkg : allPkgs) {
                    if (q.isEmpty() || pkg.toLowerCase(Locale.ROOT).contains(q)) {
                        filtered.add(pkg);
                    }
                }
                adapter.notifyDataSetChanged();
            }

            @Override
            public void afterTextChanged(Editable s) {}
        });

        final AlertDialog dlg = new AlertDialog.Builder(this)
            .setTitle("Outros aplicativos (" + allPkgs.size() + ")")
            .setView(wrap)
            .setNegativeButton("Fechar", null)
            .show();

        lv.setOnItemClickListener(new AdapterView.OnItemClickListener() {
            @Override
            public void onItemClick(AdapterView<?> parent, View view, int position, long id) {
                String chosen = filtered.get(position);
                dlg.dismiss();
                launchAppAsync(chosen, chosen);
            }
        });
    }

    private void showAdbHelpDialog() {
        String msg =
            "1. Na TV, abra Configuracoes > Meu Fire TV > Informacoes.\n\n"
            + "2. Selecione o nome do seu Fire TV e aperte OK 7 vezes ate virar desenvolvedor.\n\n"
            + "3. Volte uma tela, entre em Opcoes de desenvolvedor e ative Depuracao ADB.\n\n"
            + "4. Aqui no app, abra Conexao > Buscar na Rede Wi-Fi (ou digite o IP mostrado em Rede).\n\n"
            + "5. Na primeira conexao, marque 'Sempre permitir deste computador' na TV e aperte OK.";
        new AlertDialog.Builder(this)
            .setTitle("Como ativar o Fire TV Stick (1x)")
            .setMessage(msg)
            .setPositiveButton("Entendi", null)
            .show();
    }

    private void setConnOpen(boolean open) {
        connOpen = open;
        connDrawer.setVisibility(open ? View.VISIBLE : View.GONE);
    }

    private void setStatusState(String state, String title, String sub) {
        int col = COL_RED;
        if ("connected".equals(state)) {
            col = COL_GREEN;
        } else if ("connecting".equals(state) || "unconfigured".equals(state)) {
            col = COL_AMBER;
        }
        GradientDrawable gd = (GradientDrawable) statusDot.getBackground();
        gd.setColor(col);
        statusTitle.setText(title);
        statusSub.setText(sub);
    }

    private void setFeedback(String text, boolean isError) {
        feedbackLabel.setText(text);
        feedbackLabel.setTextColor(isError ? COL_RED : COL_CYAN);
    }

    private String getWifiIpAddress() {
        try {
            WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (wm != null) {
                WifiInfo info = wm.getConnectionInfo();
                if (info != null) {
                    int ipInt = info.getIpAddress();
                    if (ipInt != 0) {
                        return (ipInt & 0xFF) + "."
                            + ((ipInt >> 8) & 0xFF) + "."
                            + ((ipInt >> 16) & 0xFF) + "."
                            + ((ipInt >> 24) & 0xFF);
                    }
                }
            }
        } catch (Exception ignored) {
        }
        return "";
    }

    private void vibrateTap(long ms) {
        try {
            if (vibrator != null && vibrator.hasVibrator()) {
                if (Build.VERSION.SDK_INT >= 26) {
                    vibrator.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE));
                } else {
                    vibrator.vibrate(ms);
                }
            }
        } catch (Exception ignored) {
        }
    }

    private LinearLayout makeCard(int padPx) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackground(makeRoundedBox(COL_CARD, 0xFF1F2B43, dp(14)));
        box.setPadding(padPx, padPx, padPx, padPx);
        return box;
    }

    private LinearLayout makeDpadRow(View c0, View c1, View c2) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER);
        View[] items = new View[] { c0, c1, c2 };
        for (int i = 0; i < 3; i++) {
            View child = items[i] != null ? items[i] : new View(this);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(74), dp(60));
            lp.setMargins(dp(4), dp(4), dp(4), dp(4));
            row.addView(child, lp);
        }
        return row;
    }

    private Button makeDpadButton(String label, final String keyName, boolean isOk) {
        int bg = isOk ? 0xFF183454 : COL_BTN;
        int border = isOk ? COL_CYAN : COL_BORDER;
        int fg = isOk ? Color.WHITE : COL_TEXT;
        return makePillButton(label, bg, border, fg, isOk ? 17 : 20, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap("ok".equals(keyName) ? 26 : 16);
                sendKeyAsync(keyName, false);
            }
        });
    }

    private Button makeRemoteAction(String label, final String keyName, boolean supportLongPress) {
        Button b = makePillButton(label, COL_BTN, COL_BORDER, COL_TEXT, 12, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                vibrateTap(16);
                sendKeyAsync(keyName, false);
            }
        });
        if (supportLongPress) {
            b.setOnLongClickListener(new View.OnLongClickListener() {
                @Override
                public boolean onLongClick(View v) {
                    vibrateTap(34);
                    sendKeyAsync(keyName, true);
                    return true;
                }
            });
        }
        return b;
    }

    private Button makePillButton(
        String label,
        int bgColor,
        int borderColor,
        int textColor,
        int spSize,
        View.OnClickListener onClick
    ) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(textColor);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, spSize);
        b.setTypeface(null, Typeface.BOLD);
        b.setPadding(dp(8), dp(2), dp(8), dp(2));
        b.setMinimumHeight(0);
        b.setMinHeight(0);
        b.setMinimumWidth(0);
        b.setMinWidth(0);

        GradientDrawable shape = makeRoundedBox(bgColor, borderColor, dp(10));
        RippleDrawable ripple = new RippleDrawable(ColorStateList.valueOf(0x3300E5FF), shape, shape);
        b.setBackground(ripple);
        b.setOnClickListener(onClick);
        return b;
    }

    private GradientDrawable makeRoundedBox(int bgColor, int strokeColor, int radiusPx) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(bgColor);
        d.setCornerRadius(radiusPx);
        if (strokeColor != 0) {
            d.setStroke(dp(1), strokeColor);
        }
        return d;
    }

    private LinearLayout makeEqualRow(int topMarginPx) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        return row;
    }

    private TextView makeSectionLabel(String text) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextColor(COL_MUTED);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        tv.setTypeface(null, Typeface.BOLD);
        return tv;
    }

    private LinearLayout.LayoutParams topMarginLp(int topDp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        );
        lp.topMargin = dp(topDp);
        return lp;
    }

    private LinearLayout.LayoutParams equalLp(int leftDp, int heightDp, int rightDp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(heightDp), 1f);
        lp.leftMargin = dp(leftDp);
        lp.rightMargin = dp(rightDp);
        return lp;
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
