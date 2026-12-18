package com.ytlaw80.agate;
import java.util.*;
public class EvidenceTest {
    public static void main(String[] args)throws Exception{
        String log="09:00:00 INFO [Main] [Geode]: Running Geode v6.1.0 in Geometry Dash v2.2091 on Android\n"
            +"09:00:01 INFO [Main] [Geode]: Loading mod test.demo v1.2.3\n"
            +"09:00:02 ERROR [Main] [Geode]: test.demo failed to load: /data/SECRET/foo SECRET@example.org";
        Map<String,String> summary=Evidence.parse(log);
        assert summary.size()==6&&!summary.toString().contains("SECRET");
        assert summary.get("platform").equals("android")&&summary.get("evidence").equals("load");
        assert Evidence.parse(log.replace("[Geode]","[Other]"))==null;
        assert Evidence.parse(log+"\n09:00:03 ERROR [Geode]: other.demo failed to load: SECRET")==null;
        String crash="== Geode Information ==\nLoader Version: v6.1.0\n== Stack Trace ==\n"
            +"- libtest.demo.android64.so + 0xABC (SECRET)\n== Installed Mods ==\nx | [v1.2.3] test.demo";
        assert Evidence.parse(crash).get("evidence").equals("frame");
        assert Evidence.parse(crash.replace("test.demo","geode.loader"))==null;
        assert Evidence.parse(crash.replace("== Installed","- second.mod.so + 0x1\n== Installed"))==null;
        System.out.println("Evidence checks passed");
    }
}
