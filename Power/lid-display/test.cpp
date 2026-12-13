#include "lid-policy.h"
#include <cassert>
int main(){
    using A=LidPolicy::Action;
    LidPolicy p;
    assert(p.decide(true,true)==A::None);
    p.closed=false;
    assert(p.decide(true,false)==A::None);
    p.closed=true;
    assert(p.decide(false,true)==A::None);
    assert(p.decide(true,true)==A::Off);
    assert(p.ownsBlank);
    assert(p.decide(true,false)==A::None);
    assert(p.decide(true,true)==A::Off);
    p.sleeping=true;
    assert(p.decide(true,true)==A::None);
    p.closed=false;
    assert(p.decide(true,false)==A::None);
    p.sleeping=false;
    assert(p.decide(true,false)==A::On);
    assert(!p.ownsBlank);
    assert(p.decide(true,false)==A::None);
    p.closed=true;
    assert(p.decide(true,false)==A::None);
    p.closed=false;
    assert(p.decide(true,false)==A::None);
    // Quick reopen while the initial OFF request is still in flight.
    p.closed=true;
    assert(p.decide(true,true)==A::Off);
    p.closed=false;
    assert(p.decide(true,true)==A::On);
    assert(p.decide(true,true)==A::None);
}
