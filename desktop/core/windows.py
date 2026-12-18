"""Windows UI for Agate. Uses the bundled CPython and Tcl/Tk."""
import os, sys, tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
import queue, threading
sys.path.insert(0,str(Path(__file__).resolve().parent))
import desktop as core

root=tk.Tk()
root.title('Agate @VERSION@  ·  Windows x64')
root.geometry('860x580')
root.minsize(730,480)
root.option_add('*Font','{Malgun Gothic} 10')
style=ttk.Style()
style.configure('Treeview',rowheight=34)
body=ttk.Frame(root,padding=18)
body.pack(expand=True,fill='both')
def bar():
    f=ttk.Frame(body)
    f.pack(fill='x',pady=5)
    return f
def button(frame,name,fn):
    b=ttk.Button(frame,text=name,command=fn,padding=(9,5))
    b.pack(side='left',padx=3)
    return b

jobs=queue.Queue()
busy=False
page=1
more=False
rows=[]
mode=''
active_query=()
notice=tk.StringVar()
location=tk.StringVar()
def run(args,done):
    global busy
    if busy:return
    busy=True
    notice.set('요청을 처리하고 있어요…')
    root.configure(cursor='wait')
    def work():
        try: jobs.put((core.dispatch(*args),done))
        except Exception as exc: jobs.put((dict(error=str(exc)),done))
    threading.Thread(target=work,daemon=False).start()

def poll():
    global busy
    root.after(100,poll)
    if jobs.empty():return
    out,done=jobs.get_nowait()
    busy=False
    root.configure(cursor='')
    notice.set(out.get('error') or out.get('message') or '')
    if 'error' in out:
        messagebox.showerror('Agate',out['error'])
    else: done(out)

def show(kind,result,criteria=()):
    global rows,mode,page,more,active_query
    tree.delete(*tree.get_children())
    mode=kind
    rows=result['items']
    page=result.get('page',1)
    more=result.get('more',False)
    active_query=criteria
    location.set(str(core.folder()))
    title.set(kind+'   ·   '+str(len(rows))+'개'+(f'   /   {page}쪽' if criteria else ''))
    for n,row in enumerate(rows):
        tree.insert('', 'end',iid=str(n),values=(row['name'],row['version'],row['detail'].replace('\n',' · ')))
    if rows:tree.selection_set('0')
    prev.configure(state='normal' if criteria and page>1 else 'disabled')
    nxt.configure(state='normal' if more else 'disabled')
    first.configure(state='normal' if rows else 'disabled')
    second.configure(state='normal' if rows and kind!='모드 관리' else 'disabled')
    detail.set('')
    update()

def update(*_):
    if not tree.selection():return
    row=rows[int(tree.selection()[0])]
    first.configure(text={'apply':'이식본 적용','restore':'원본 복구','port':'이식본 받기','candidate':'미검증 원본 받기'}[row['action']])
    second.configure(state='normal' if row['action']=='port' else 'disabled')
    detail.set(row['id']+'   ·   '+row['detail'].replace('\n',' · '))

def manage(*args):
    run(args or ('status',),lambda result:show('모드 관리',result))
def choose():
    if busy:return
    path=filedialog.askdirectory(title='Geometry Dash의 geode/mods 폴더 선택',mustexist=True)
    if path:manage('folder',path)
def browse():
    run(('discover','win'),lambda result:show('공개 이식본',result))
def search(p=1,criteria=None):
    gd,q=criteria or (versions.get(),query.get().strip())
    run(('search','win',gd,str(p),q),lambda result:show('Geode 구버전 검색',result,(gd,q)))
def opened(result):
    try:os.startfile(result['archive'] if result['archive'].endswith('.html') else str(Path(result['archive']).parent))
    except OSError:messagebox.showinfo('저장 위치',result['archive'])
def perform(original=False):
    if busy or not tree.selection():return
    row=rows[int(tree.selection()[0])]
    act=row['action']
    if act in ('apply','restore'):
        msg=('백업한 원본을 복구합니다.' if act=='restore' else '공개 이식본을 내려받고 기존 파일을 백업한 뒤 교체합니다. 게임이 충돌할 수 있습니다.')
        if messagebox.askokcancel(row['name'],msg+'\n게임을 종료하고 작업이 끝날 때까지 실행하지 마세요.',default='cancel'):
            run((act,row['id'],row['token']),lambda result:(messagebox.showinfo('Agate',result['message']),manage()))
        return
    kind='original' if original else act
    if kind=='candidate' and not messagebox.askokcancel('미검증 원본','구버전 파일은 현재 버전에서 동작하지 않을 수 있습니다. 별도 폴더에 받을까요?',default='cancel'):return
    args=('download','win',kind,row['id'],row['version'],row['token'] if kind=='port' else row['original'])
    run(args+((active_query[0],) if kind=='candidate' else ()),opened)

def receipt(action):
    try:
        return core.dispatch('first-run',action)['message']
    except (OSError,ValueError,TypeError):
        return 'unavailable'

def privacy(startup=False):
    state=receipt('state')
    if state=='ask' or (not startup and state=='off'):
        agreed=messagebox.askyesno('Agate · 최초 실행 통계',
            'Agate의 최초 실행 통계에 참여할까요?\n\n'
            '운영체제 종류, 앱 버전, 무작위 중복 방지 값만 Agate 서버에 한 번 보내요. '
            '계정, 기기 번호, 모드 목록, 오류 기록은 보내지 않아요.\n\n'
            '실패하면 7일 동안 앱을 열 때 재시도해요. 통계 설정에서 중단할 수 있어요. '
            '이미 합산된 기록은 개별 삭제할 수 없어요. 거절해도 모든 기능을 쓸 수 있어요.',
            default='no',parent=root)
        state=receipt('accept' if agreed else 'decline')
        startup=True
    if state=='pending':
        if startup:
            threading.Thread(target=receipt,args=('send',),daemon=True).start()
        elif messagebox.askyesno('최초 실행 통계','전송 대기 중이에요. 이후 재시도를 중단할까요?',
                                  default='no',parent=root):
            receipt('decline')
    elif not startup:
        messagebox.showinfo('최초 실행 통계',{'sent':'전송을 마쳤어요. 더 이상 전송하지 않아요.',
                'expired':'재시도가 종료됐어요. 더 이상 전송하지 않아요.'}.get(state,'설정을 읽을 수 없어요. 전송하지 않았어요.'),parent=root)

head=bar()
ttk.Label(head,text='Agate',font=('Segoe UI',21,'bold')).pack(side='left',padx=(0,25))
button(head,'모드 관리',manage)
button(head,'모드 폴더 선택',choose)
button(head,'호환성 분석',lambda:run(('scan',),opened))
button(head,'공개 이식본',browse)
ttk.Label(body,textvariable=location,wraplength=670).pack(anchor='w')
f=bar()
ttk.Label(f,text='원본 GD').pack(side='left')
versions=ttk.Combobox(f,values=core.VERSIONS,width=10,state='readonly')
versions.current(0)
versions.pack(side='left',padx=6)
query=ttk.Entry(f)
query.pack(side='left',fill='x',expand=True,padx=6)
query.bind('<Return>',lambda _:search())
button(f,'구버전 검색',search)
prev=button(f,'이전',lambda:search(page-1,active_query))
nxt=button(f,'다음',lambda:search(page+1,active_query))
prev.configure(state='disabled')
nxt.configure(state='disabled')
ttk.Label(body,text='검색 시 모드 이름 또는 ID와 GD 버전, 플랫폼을 Geode에 전송합니다.').pack(anchor='w')
title=tk.StringVar()
ttk.Label(body,textvariable=title,font=('Malgun Gothic',12,'bold')).pack(anchor='w',pady=8)
holder=ttk.Frame(body)
holder.pack(fill='both',expand=True)
tree=ttk.Treeview(holder,columns=('name','v','detail'),show='headings',selectmode='browse')
for col,name,width in [('name','모드',212),('v','버전',85),('detail','검사 결과 및 조건',380)]:
    tree.heading(col,text=name,anchor='w')
    tree.column(col,width=width)
scroll=ttk.Scrollbar(holder,command=tree.yview)
scroll.pack(side='right',fill='y')
tree.configure(yscrollcommand=scroll.set)
tree.pack(fill='both',expand=True)
tree.bind('<<TreeviewSelect>>',update)
detail=tk.StringVar()
ttk.Label(body,textvariable=detail,wraplength=675).pack(anchor='w',pady=8)
actions=bar()
ttk.Button(actions,text='통계 설정',command=privacy).pack(side='right',padx=5)
first=button(actions,'이식본 적용',perform)
second=button(actions,'원본 받기',lambda:perform(True))
ttk.Label(actions,text='이식 대상   GD 2.2091 · Geode 6.1.0').pack(side='right')
ttk.Label(body,textvariable=notice,wraplength=680).pack(anchor='w')
root.protocol('WM_DELETE_WINDOW',lambda:root.destroy() if not busy else messagebox.showinfo('Agate','작업이 끝난 뒤 닫아 주세요.'))
poll()
manage()
root.after_idle(lambda:privacy(True))
root.mainloop()
