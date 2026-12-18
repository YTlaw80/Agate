package com.ytlaw80.agate;

import android.app.*;
import android.os.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.content.*;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import android.net.Uri;
import android.text.*;
import java.util.*;
import java.io.*;
import java.util.concurrent.*;
import static com.ytlaw80.agate.Engine.*;

public final class Main extends Activity {
    static final int BG=0xff10111c,CARD=0xff1c1d30,LINE=0xff32344b,PURPLE=0xffb9a9ff,
        WHITE=0xfff6f5ff,MUTED=0xffb7bbd4,GOOD=0xff72e1c6,BAD=0xffffa697;
    static final String[] VERSIONS={"2.2081","2.2074","2.206","2.204"};
    final ExecutorService worker=Executors.newSingleThreadExecutor();
    LinearLayout root,body; ScrollView scroll;
    Storage storage;
    FirstRun firstRun;
    Incidents incidents;
    AlertDialog consent;
    void sendReceipt(){
        new Thread(()->firstRun.update("send"),"Agate first run").start();
    }
    void privacy(boolean startup){
        if(isFinishing()||isDestroyed()||firstRun==null)return;
        String state=firstRun.update("state");
        AlertDialog.Builder b=new AlertDialog.Builder(this).setTitle("최초 실행 통계");
        if(state.equals("ask")||(!startup&&state.equals("off"))){
            consent=b.setTitle("Agate의 최초 실행 통계에 참여할까요?")
             .setMessage("운영체제 종류, 앱 버전, 무작위 중복 방지 값만 Agate 서버에 한 번 보내요. 계정, 기기 번호, 모드 목록, 오류 기록은 보내지 않아요.\n\n실패하면 7일 동안 앱을 열 때 재시도해요. 통계 설정에서 중단할 수 있어요. 이미 합산된 기록은 개별 삭제할 수 없어요. 거절해도 모든 기능을 쓸 수 있어요.")
             .setNegativeButton("참여 안 함",(d,i)->firstRun.update("decline"))
             .setOnCancelListener(d->firstRun.update("decline"))
             .setPositiveButton("한 번 보내기",(d,i)->{
                if(firstRun.update("accept").equals("pending"))sendReceipt();
             }).show();
        }else if(state.equals("pending")){
            if(startup)sendReceipt();
            else b.setMessage("전송 대기 중이에요. 이후 재시도를 중단할까요?")
              .setNegativeButton("유지",null).setPositiveButton("재시도 중단",(d,i)->firstRun.update("decline")).show();
        }else if(!startup){
            b.setMessage(state.equals("sent")?"전송을 마쳤어요. 더 이상 전송하지 않아요.":
              state.equals("expired")?"재시도가 종료됐어요. 더 이상 전송하지 않아요.":"설정을 읽을 수 없어 전송하지 않았어요.")
              .setPositiveButton("확인",null).show();
        }
    }
    int tab,version,page=1;
    boolean busy=false;
    String abi="android64",query="",exportHash="",message="";
    Page results;
    List<Mod> scanned=new ArrayList<>(),saved=new ArrayList<>();
    int dp(int x){return Math.round(x*getResources().getDisplayMetrics().density);}
    GradientDrawable bg(int color,int border,int radius){
        GradientDrawable g=new GradientDrawable();g.setCornerRadius(dp(radius));g.setColor(color);
        if(border!=0)g.setStroke(dp(1),border);return g;
    }
    <T extends View>T add(LinearLayout parent,T view,int width,int height,int top){
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(width,height);
        if(width==0)lp.weight=1;
        lp.topMargin=dp(top);parent.addView(view,lp);return view;
    }
    LinearLayout box(LinearLayout p,boolean row,int top){
        LinearLayout g=new LinearLayout(this);g.setOrientation(row?0:1);g.setGravity(Gravity.CENTER_VERTICAL);
        if(p!=null)add(p,g,-1,-2,top);return g;
    }
    void space(LinearLayout p){add(p,new View(this),dp(9),1,0);}
    TextView label(LinearLayout p,String s,int size,int color,boolean bold,int top){
        TextView v=new TextView(this);v.setText(s);v.setTextSize(size);v.setTextColor(color);
        v.setIncludeFontPadding(false);v.setLineSpacing(dp(2),1);v.setTypeface(Typeface.create("sans-serif",bold?1:0));
        return add(p,v,p.getOrientation()==0?0:-1,-2,top);
    }
    TextView action(LinearLayout p,String text,int fill,int color,int top,Runnable fn){
        TextView v=label(p,text,15,color,true,top);
        v.setGravity(Gravity.CENTER);v.setMinHeight(dp(48));v.setPadding(dp(7),dp(9),dp(7),dp(9));
        v.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x25ffffff),bg(fill,fill==CARD?LINE:0,13),null));
        v.setFocusable(true);v.setOnClickListener(x->{if(!busy)fn.run();});return v;
    }
    LinearLayout card(int top){
        LinearLayout c=box(body,false,top);c.setPadding(dp(17),dp(15),dp(17),dp(16));c.setBackground(bg(CARD,LINE,19));return c;
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state); storage=new Storage(this);
        abi=Arrays.asList(Build.SUPPORTED_ABIS).contains("arm64-v8a")?"android64":"android32";
        if(state!=null){abi=state.getString("abi",abi);exportHash=state.getString("export","");tab=state.getInt("tab");}
        root=box(null,false,0);root.setGravity(Gravity.TOP);root.setBackgroundColor(BG);
        if(Build.VERSION.SDK_INT>=30)getWindow().setDecorFitsSystemWindows(false);
        root.setOnApplyWindowInsetsListener((v,i)->{
            if(Build.VERSION.SDK_INT>=30){
                Insets edges=i.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.ime()|WindowInsets.Type.displayCutout());
                v.setPadding(edges.left,edges.top,edges.right,edges.bottom);
            }return i;
        });
        try{
            String release=getPackageManager().getPackageInfo(getPackageName(),0).versionName;
            boolean debug=(getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE)!=0;
            incidents=new Incidents(this,debug);
            firstRun=new FirstRun(getNoBackupFilesDir(),release,debug?(v,k)->false:FirstRun::post);
        }catch(Exception ignored){}
        setContentView(root);if(tab==2)open(2);else render();
        root.post(()->{
            privacy(true);
            if(incidents==null)return;
            if(consent!=null&&consent.isShowing())consent.setOnDismissListener(d->{if(!isDestroyed())incidents.scan(null,false);});
            else incidents.scan(null,false);
        });
    }
    @Override protected void onSaveInstanceState(Bundle b){super.onSaveInstanceState(b);b.putString("abi",abi);b.putString("export",exportHash);b.putInt("tab",tab);}
    @Override protected void onDestroy(){worker.shutdownNow();super.onDestroy();}
    void open(int i){
        tab=i;message="";
        if(tab==2)job("보관함 확인 중",()->storage.saved(abi),list->saved=list);
        else render();
    }
    void render(){
        root.removeAllViews();
        LinearLayout head=box(root,true,0);head.setPadding(dp(21),dp(16),dp(20),dp(15));
        ImageView mark=new ImageView(this);mark.setImageResource(R.drawable.agate);add(head,mark,dp(32),dp(35),0);space(head);
        label(head,"Agate",25,WHITE,true,0);
        TextView arch=action(head,abi.equals("android64")?"ARM64  ▾":"ARM32  ▾",CARD,PURPLE,0,this::cpu);
        arch.getLayoutParams().width=dp(96);((LinearLayout.LayoutParams)arch.getLayoutParams()).weight=0;
        arch.setMinHeight(dp(42));arch.setTextSize(14);
        LinearLayout tabs=box(root,true,0);tabs.setPadding(dp(18),0,dp(18),dp(6));
        String[] names={"호환성 분석","구버전 검색","보관함"};
        for(int i=0;i<3;i++){
            final int n=i;
            TextView t=action(tabs,names[i],i==tab?0xff332d55:BG,i==tab?0xffd5ccff:MUTED,0,()->open(n));
            t.setSelected(tab==i);t.setTextSize(14);
        }
        scroll=new ScrollView(this);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        body=box(null,false,0);body.setPadding(dp(20),dp(12),dp(20),dp(34));
        scroll.addView(body,new ScrollView.LayoutParams(-1,-2));
        if(!message.isEmpty()){
            TextView msg=label(body,message,14,busy?PURPLE:WHITE,false,2);
            msg.setPadding(dp(12),dp(12),dp(12),dp(12));msg.setBackground(bg(0xff28263d,0,12));
        }
        if(busy){add(body,new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal),-1,dp(14),10).setIndeterminate(true);return;}
        if(tab==0)analysis();else if(tab==1)searchPanel();else library();
        if(tab==0&&incidents!=null)action(body,"모드 오류 제보",CARD,MUTED,18,incidents::settings);
        if(tab==0&&firstRun!=null)action(body,"통계 설정",CARD,MUTED,18,()->privacy(false));
    }
    void cpu(){
        new AlertDialog.Builder(this).setTitle("분석할 게임 아키텍처").setItems(new String[]{"ARM64 · 64비트","ARM32 · 32비트"},(d,i)->{
            abi=i==0?"android64":"android32";results=null;scanned.clear();saved.clear();open(tab);
        }).show();
    }
    void analysis(){
        LinearLayout hero=card(5);
        GradientDrawable panel=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{0xff33295f,0xff1b1c33});
        panel.setCornerRadius(dp(20));panel.setStroke(dp(1),0xff514578);hero.setBackground(panel);
        label(hero,"GD "+GD+"    /    Geode "+GEODE,13,0xffcfc2ff,true,2);
        label(hero,"모드 호환성 확인",24,WHITE,true,13);
        label(hero,".geode 파일이나 mods 폴더를 선택하면\n이 기기에서 버전과 필수 모드를 확인해요.",15,0xffd9d7ef,false,8);
        LinearLayout buttons=box(hero,true,21);
        action(buttons,"파일 선택",PURPLE,BG,0,()->pick(false));space(buttons);
        action(buttons,"폴더 선택",0xff40395f,WHITE,0,()->pick(true));
        if(scanned.isEmpty()){
            label(body,"검사 항목",19,WHITE,true,26);
            String[][] help={{"01","게임과 로더 버전","GD와 Geode 버전 조건을 비교해요."},{"02","실행 파일","선택한 ARM 아키텍처와 ELF 헤더를 확인해요."},{"03","의존성 및 충돌","함께 고른 모드 간의 요구 조건을 검사해요."}};
            for(String[] h:help){
                LinearLayout line=box(body,true,19);
                TextView n=label(line,h[0],14,PURPLE,true,0);n.getLayoutParams().width=dp(42);((LinearLayout.LayoutParams)n.getLayoutParams()).weight=0;
                LinearLayout copy=box(null,false,0);add(line,copy,0,-2,0);
                label(copy,h[1],16,WHITE,true,0);label(copy,h[2],14,MUTED,false,4);
            }
        }else{
            label(body,"분석 결과  "+scanned.size(),19,WHITE,true,22);
            for(Mod m:scanned)modCard(m,false);
        }
        label(body,"파일을 업로드하거나 실행하지 않아요. 조건이 맞아도 실제 게임에서의 작동은 별도 확인이 필요해요.",13,MUTED,false,24);
    }
    void pick(boolean folder){
        Intent i=new Intent(folder?Intent.ACTION_OPEN_DOCUMENT_TREE:Intent.ACTION_OPEN_DOCUMENT);
        if(!folder)i.addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
        launch(i,folder?2:1);
    }
    void launch(Intent i,int code){
        try{startActivityForResult(i,code);}catch(ActivityNotFoundException e){message="기기에서 파일 선택기를 열 수 없어요.";render();}
    }
    @Override protected void onActivityResult(int code,int status,Intent data){
        super.onActivityResult(code,status,data);
        if(status!=RESULT_OK||data==null)return;
        Uri uri=data.getData();
        if(code>=Incidents.REVIEW&&code<=Incidents.MANUAL){if(incidents!=null)incidents.selected(code,uri);return;}
        if(code==3&&uri!=null){
            String hash=exportHash;
            job("파일 저장 중",()->{storage.export(hash,uri);return "원본 파일을 내보냈어요.";},s->message=s);
            return;
        }
        List<Uri> files=new ArrayList<>();ClipData clip=data.getClipData();
        if(clip!=null){for(int i=0;i<clip.getItemCount();i++)files.add(clip.getItemAt(i).getUri());}
        else if(uri!=null)files.add(uri);
        scanned.clear();tab=0;
        job("호환성 분석 중",()->storage.scan(code==2?storage.children(uri):files,abi),list->scanned=list);
    }
    void modCard(Mod m,boolean owned){
        LinearLayout c=card(12);
        label(c,m.status(),13,!m.error.isEmpty()||!m.issues.isEmpty()?BAD:m.notes.isEmpty()?GOOD:PURPLE,true,0);
        label(c,m.name+(m.version.isEmpty()?"":"  v"+m.version),18,WHITE,true,6);
        if(!m.error.isEmpty()){label(c,m.error,14,BAD,false,8);return;}
        label(c,m.id+"\nGD "+m.gd+"   ·   Geode "+m.sdk,13,MUTED,false,5);
        for(String item:m.issues)label(c,item,14,BAD,false,7);
        for(String item:m.notes)label(c,item,14,0xffd2c7ff,false,7);
        if(owned){
            label(c,"SHA-256 확인됨  ·  "+m.hash.substring(0,12)+"…",13,GOOD,false,12);
            action(c,"원본 파일 내보내기",0xff363152,WHITE,12,()->{
                exportHash=m.hash;
                launch(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream")
                    .putExtra(Intent.EXTRA_TITLE,m.id+".geode"),3);
            });
            action(c,"보관함에서 삭제",CARD,MUTED,6,()->new AlertDialog.Builder(this).setTitle("보관함에서 삭제할까요?")
                .setMessage(m.name+"의 앱 내부 사본만 삭제해요.").setNegativeButton("취소",null)
                .setPositiveButton("삭제",(d,i)->job("정리 중",()->{require(storage.location(m.hash).delete(),"삭제 실패");return storage.saved(abi);},l->saved=l)).show());
        }
    }
    void searchPanel(){
        label(body,"구버전 모드 찾기",23,WHITE,true,9);
        label(body,"원본이 지원한 GD 버전을 선택하세요.",14,MUTED,false,7);
        LinearLayout filters=box(body,true,15);
        for(int i=0;i<VERSIONS.length;i++){
            int idx=i;if(i!=0)space(filters);
            action(filters,VERSIONS[i],version==i?0xff3b3264:CARD,version==i?0xffdfd6ff:MUTED,0,()->{version=idx;results=null;message="";render();}).setTextSize(13);
        }
        LinearLayout r=box(body,true,12);
        EditText input=add(r,new EditText(this),0,dp(50),0);
        input.setHint("모드 이름 또는 ID");input.setText(query);input.setSingleLine(true);input.setTextColor(WHITE);input.setHintTextColor(MUTED);
        input.setPadding(dp(13),0,dp(13),0);input.setTextSize(16);input.setBackground(bg(CARD,LINE,13));input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(100)});
        input.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int st,int len,int after){}
            public void onTextChanged(CharSequence s,int st,int before,int len){query=s.toString();}
            public void afterTextChanged(Editable e){}
        });
        input.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        input.setOnEditorActionListener((v,id,e)->{if(id==EditorInfo.IME_ACTION_SEARCH){lookup(1);return true;}return false;});
        space(r);TextView go=action(r,"검색",PURPLE,BG,0,()->lookup(1));
        go.getLayoutParams().width=dp(76);((LinearLayout.LayoutParams)go.getLayoutParams()).weight=0;
        label(body,"검색어, 버전, 아키텍처만 Geode에 보냅니다. 빈 검색어로도 목록을 볼 수 있어요.",13,MUTED,false,11);
        if(results==null){
            LinearLayout c=card(20);
            label(c,"먼저 찾아보기",15,WHITE,true,0);
            for(String s:new String[]{"Bongo Cat","Separate Dual Icons","More Difficulties"}){
                TextView b=action(c,s+"    →",CARD,PURPLE,8,()->{query=s;lookup(1);});b.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);
            }
            return;
        }
        label(body,results.items.isEmpty()?"일치하는 모드가 없어요":"검색 결과  ·  "+page+"페이지",18,WHITE,true,20);
        for(Item item:results.items){
            LinearLayout c=card(11);
            label(c,item.name+"   v"+item.version,18,WHITE,true,0);
            label(c,item.id+"\nGD "+item.gd+"   ·   Geode "+item.sdk,14,MUTED,false,7);
            action(c,"구버전 원본 받기",0xff39335a,WHITE,13,()->new AlertDialog.Builder(this)
                .setTitle(item.name+" 다운로드").setMessage("GD "+item.gd+"용 원본이에요. 현재 버전에서의 작동은 검증되지 않았어요. SHA-256과 패키지를 확인하고 보관함에만 저장해요.")
                .setNegativeButton("취소",null).setPositiveButton("받기",(d,i)->fetch(item)).show());
        }
        LinearLayout paging=box(body,true,16);
        if(page>1)action(paging,"이전",CARD,WHITE,0,()->lookup(page-1));
        if(page>1&&results.more)space(paging);
        if(results.more)action(paging,"다음",CARD,WHITE,0,()->lookup(page+1));
    }
    void lookup(int n){
        if(getCurrentFocus()!=null)getSystemService(InputMethodManager.class).hideSoftInputFromWindow(getCurrentFocus().getWindowToken(),0);
        String q=query.trim();results=null;
        job("Geode에서 검색 중",()->search(q,VERSIONS[version],abi,n),p->{page=n;results=p;});
    }
    void fetch(Item item){
        job("원본 다운로드 및 검증 중",()->{storage.fetch(item);return storage.saved(abi);},list->{saved=list;tab=2;message="원본을 보관함에 저장했어요.";});
    }
    void library(){
        label(body,"내 보관함  "+saved.size(),23,WHITE,true,10);
        label(body,"현재 기준  ·  GD "+GD+"   /   Geode "+GEODE,14,PURPLE,false,8);
        label(body,"받은 원본은 앱 안에만 저장돼요. 내보낸 파일은 게임에 자동 설치되지 않아요.",14,MUTED,false,8);
        if(saved.isEmpty()){
            LinearLayout c=card(20);label(c,"저장한 모드가 없어요",17,WHITE,true,3);
            action(c,"구버전 모드 찾기",PURPLE,BG,16,()->open(1));
        }
        for(Mod m:saved)modCard(m,true);
    }
    interface Result<T>{void accept(T value);}
    <T>void job(String status,Callable<T> work,Result<T> done){
        if(busy)return;
        busy=true;message=status;render();
        worker.execute(()->{
            try{
                T result=work.call();
                runOnUiThread(()->{if(isDestroyed())return;busy=false;message="";done.accept(result);render();});
            }catch(Exception e){
                runOnUiThread(()->{if(isDestroyed())return;busy=false;message=Storage.error(e);render();});
            }
        });
    }
}
