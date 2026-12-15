import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;

public class NativeQuote {
  public static void main(String[] args) throws Exception {
    // Local disposable endpoint only. Business response is actually checked.
    HttpURLConnection c = (HttpURLConnection) new URL(args[0]).openConnection(Proxy.NO_PROXY);
    c.setConnectTimeout(5000); c.setReadTimeout(5000);
    String body;
    try(InputStream in=c.getInputStream()) {
      body=new String(in.readAllBytes(),StandardCharsets.UTF_8);
    }
    c.disconnect();
    if(!body.replace(" ","").equals("{\"amount\":100}")) throw new AssertionError(body);
    // Fixture-generated JUnit envelope; not a JUnit framework test.
    Files.writeString(Path.of(args[1]),"<testsuite><testcase classname=\"Demo\" name=\"works\"/></testsuite>");
  }
}
