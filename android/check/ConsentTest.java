package com.ytlaw80.agate;
import java.io.*;
import java.nio.file.*;
import java.util.*;

public class ConsentTest {
    public static void main(String[] args) throws Exception {
        File dir=Files.createTempDirectory("agate-check").toFile();
        List<String> sent=new ArrayList<>();
        FirstRun.Sender fake=(v,key)->{sent.add(v+":"+key);return sent.size()>1;};
        FirstRun a=new FirstRun(dir,"0.1.1",fake);
        assert a.update("send").equals("ask");
        assert a.update("decline").equals("off");
        assert a.update("send").equals("off");
        assert sent.isEmpty();
        assert a.update("accept").equals("pending");
        assert a.update("send").equals("pending");
        FirstRun b=new FirstRun(dir,"0.2.0",fake);
        assert b.update("send").equals("sent");
        assert b.update("send").equals("sent");
        assert b.update("accept").equals("sent");
        assert sent.size()==2&&sent.get(0).equals(sent.get(1));
        assert sent.get(0).matches("0[.]1[.]1:[0-9a-f]{64}");
        assert Files.size(b.file)==4;
        Files.delete(b.file);
        assert a.update("accept").equals("pending");
        assert a.update("decline").equals("expired");
        assert a.update("send").equals("expired");
        Files.write(a.file,("pending 100 0.1.1 "+sent.get(0).split(":")[1]).getBytes("UTF-8"));
        assert a.update("send").equals("expired");
        assert sent.size()==2;
        Files.delete(a.file);
        Files.delete(dir.toPath());
        System.out.println("Consent checks passed");
    }
}
